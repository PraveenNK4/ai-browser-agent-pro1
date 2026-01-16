import asyncio
import json
import logging
import os
from playwright.async_api import async_playwright
from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage, SystemMessage
from dotenv import load_dotenv
from agent_memory import AgentMemory
from credential_vault import CredentialVault
from reporting import ReportGenerator
from urllib.parse import urlparse

# Load environment variables from .env file
load_dotenv()

logger = logging.getLogger("agent")

class AgentEngine:
    def __init__(self, connection_manager):
        self.manager = connection_manager
        self.is_running = False
        self.history = []
        self.memory = AgentMemory()
        self.vault = CredentialVault()
        self.stop_event = asyncio.Event()
        try:
            self.vault.unlock()
        except Exception as e:
            logger.warning(f"Vault not available: {e}")

    async def stop(self):
        """Stop the running agent"""
        self.stop_event.set()
        await self.manager.broadcast(json.dumps({"type": "status", "content": "🛑 Agent stopped by user"}))

    def _get_safe_history(self, limit=None):
        """Get history without non-serializable objects (like bytes)"""
        safe_history = []
        source = self.history[-limit:] if limit else self.history
        
        for item in source:
            safe_item = item.copy()
            # Remove any bytes objects
            for key, value in list(safe_item.items()):
                if isinstance(value, bytes):
                    del safe_item[key]
            safe_history.append(safe_item)
        return safe_history

    async def run(self, task: str):
        """Run the agent on a task"""
        self.stop_event.clear()
        self.history = []
        self.memory.load_memory() # Reload memory just in case
        self.is_running = True
        await self.manager.broadcast(json.dumps({"type": "log", "content": f"🚀 Starting task: {task}"}))
        
        try:
            # Detect and retrieve vault credentials
            vault_refs = self._detect_vault_references(task)
            vault_data = {}
            
            if vault_refs:
                await self.manager.broadcast(json.dumps({"type": "log", "content": f"🔐 Detected {len(vault_refs)} vault reference(s)"}))
                for ref in vault_refs:
                    creds = self.vault.retrieve(ref)
                    if creds:
                        vault_data[ref] = creds
                        await self.manager.broadcast(json.dumps({"type": "log", "content": f"✅ Retrieved credentials: {ref}"}))
                    else:
                        await self.manager.broadcast(json.dumps({"type": "log", "content": f"⚠️  Credentials not found: {ref}"}))
            
            
            # Create two versions of the task:
            # 1. task_for_llm: with placeholders ({{USERNAME}}, {{PASSWORD}}) - LLM sees this
            # 2. task_with_creds: with actual credentials - execution uses this
            task_for_llm = task
            task_with_creds = task
            
            if vault_data:
                for ref, creds in vault_data.items():
                    # For LLM: replace @vault.key with placeholders
                    placeholder_text = "\n".join([f"- {k.upper()}: {{{{{k.upper()}}}}}" for k in creds.keys()])
                    task_for_llm = task_for_llm.replace(f"@vault.{ref}", placeholder_text)
                    
                    # For execution: replace @vault.key with actual values
                    actual_text = "\n".join([f"- {k}: {v}" for k, v in creds.items()])
                    task_with_creds = task_with_creds.replace(f"@vault.{ref}", actual_text)
            
            # Parse task into explicit steps
            task_steps = self._parse_task_steps(task_for_llm)  # Use LLM version for parsing
            completed_steps = []
            
            if task_steps:
                await self.manager.broadcast(json.dumps({"type": "log", "content": f"📋 Identified {len(task_steps)} steps to complete"}))
            
            # Check for similar past tasks
            similar_tasks = self.memory.get_similar_tasks(task, limit=2)
            if similar_tasks:
                await self.manager.broadcast(json.dumps({"type": "log", "content": f"💡 Found {len(similar_tasks)} similar past task(s)"}))
            
            # Initialize Ollama (configurable model)
            model_name = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")  # Can use qwen2.5:20b, llama3.1, etc.
            llm = ChatOllama(
                model=model_name,
                temperature=0.0,
                num_ctx=64000,
            )
            
            await self.manager.broadcast(json.dumps({"type": "log", "content": f"✅ Using Ollama {model_name}"}))
            
            # Initialize report generator
            report = ReportGenerator()
            report.start_report(task)
            await self.manager.broadcast(json.dumps({"type": "log", "content": "📄 Report generation enabled"}))
            
            # Launch browser
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=False)
                context = await browser.new_context()
                page = await context.new_page()
                
                await self.manager.broadcast(json.dumps({"type": "log", "content": "🌐 Browser launched"}))
                
                # Main agent loop
                step_num = 0
                consecutive_failures = 0
                max_failures = 5
                max_steps = 20  # Prevent infinite loops
                task_success = False
                start_url = None # Keep this from original
                max_consecutive_failures = 3 # Keep this from original
                
                for step_num in range(max_steps):
                    if not self.is_running:
                        break
                    
                    # Stop if too many consecutive failures
                    if consecutive_failures >= max_consecutive_failures:
                        await self.manager.broadcast(json.dumps({"type": "log", "content": f"❌ Stopping due to {consecutive_failures} consecutive failures"}))
                        break
                    
                    # Get page state
                    url = page.url
                    title = await page.title()
                    
                    # Get visible text from page
                    try:
                        page_text = await page.evaluate("""
                            () => {
                                const body = document.body;
                                return body ? body.innerText.substring(0, 2000) : '';
                            }
                        """)
                    except:
                        page_text = "Could not extract page text"
                    
                    # Get accessibility tree for better element detection
                    try:
                        accessibility_tree = await page.accessibility.snapshot()
                        # Extract key interactive elements
                        interactive_elements = []
                        def extract_interactive(node, depth=0):
                            if depth > 3:  # Limit depth
                                return
                            if node and 'role' in node:
                                role = node.get('role', '')
                                name = node.get('name', '')
                                value = node.get('value', '')
                                if role in ['button', 'link', 'textbox', 'combobox', 'listbox', 'option']:
                                    elem_info = f"{role}: {name}"
                                    if value:
                                        elem_info += f" (value: {value})"
                                    interactive_elements.append(elem_info)
                                if 'children' in node:
                                    for child in node['children']:
                                        extract_interactive(child, depth + 1)
                        
                        if accessibility_tree:
                            extract_interactive(accessibility_tree)
                        
                        accessibility_info = "\n".join(interactive_elements[:30])  # Increased to 30 elements
                    except:
                        accessibility_info = "Accessibility tree not available"
                    
                    # Extract actual DOM selectors for interactive elements
                    try:
                        dom_selectors = await page.evaluate("""
                            () => {
                                const selectors = [];
                                // Get all interactive elements
                                const elements = document.querySelectorAll('input, button, select, a, [role="button"], [role="link"]');
                                elements.forEach((el, idx) => {
                                    if (idx >= 20) return; // Limit to 20
                                    
                                    let selector = '';
                                    // Prefer ID
                                    if (el.id) {
                                        selector = '#' + el.id;
                                    }
                                    // Then data-test attributes
                                    else if (el.getAttribute('data-test')) {
                                        selector = '[data-test="' + el.getAttribute('data-test') + '"]';
                                    }
                                    // Then class
                                    else if (el.className && typeof el.className === 'string') {
                                        const classes = el.className.split(' ').filter(c => c && !c.match(/^[0-9]/));
                                        if (classes.length > 0) {
                                            selector = '.' + classes[0];
                                        }
                                    }
                                    // Fallback to tag name
                                    else {
                                        selector = el.tagName.toLowerCase();
                                    }
                                    
                                    const text = el.textContent?.trim().substring(0, 30) || '';
                                    const type = el.tagName.toLowerCase();
                                    
                                    // For select elements, also show available options
                                    if (type === 'select') {
                                        const options = Array.from(el.options).map(opt => 
                                            `${opt.value}="${opt.text}"`
                                        ).join(', ');
                                        selectors.push(`${type}: "${text}" -> ${selector} [options: ${options}]`);
                                    } else {
                                        selectors.push(`${type}: "${text}" -> ${selector}`);
                                    }
                                });
                                return selectors.join('\\n');
                            }
                        """)
                    except:
                        dom_selectors = "DOM selectors not available"
                    
                    # Take screenshot (with timeout handling)
                    screenshot_b64 = None
                    try:
                        screenshot_bytes = await page.screenshot(timeout=5000)
                        import base64
                        screenshot_b64 = base64.b64encode(screenshot_bytes).decode('utf-8')
                        await self.manager.broadcast(json.dumps({
                            "type": "screenshot", 
                            "content": f"data:image/png;base64,{screenshot_b64}"
                        }))
                    except Exception as screenshot_error:
                        # Screenshot failed, continue without it
                        logger.warning(f"Screenshot failed: {screenshot_error}")
                    
                    # Ask LLM what to do next (text-only with accessibility tree)
                    last_action = self.history[-1] if self.history else None
                    
                    # Smart auto-completion - detect based on strong evidence
                    if task_steps:
                        for step in task_steps:
                            if step not in completed_steps:
                                # Check for strong completion evidence
                                if self._check_step_completion_smart(step, self.history, page_text, url):
                                    completed_steps.append(step)
                                    await self.manager.broadcast(json.dumps({"type": "log", "content": f"✓ Completed: {step}"}))
                    
                    # Build step status for LLM
                    if task_steps:
                        remaining_steps = [s for s in task_steps if s not in completed_steps]
                        step_status = f"\n\nTask Progress:\n"
                        for step in task_steps:
                            status = "✓" if step in completed_steps else "○"
                            step_status += f"{status} {step}\n"
                        step_status += f"\nNext: Focus on completing the first uncompleted step above."
                    else:
                        step_status = ""
                    
                    # Detect version information and other metadata from page text
                    detected_info = self._detect_page_info(page_text)
                    
                    # Check if last action failed and provide guidance
                    failure_guidance = ""
                    if len(self.history) >= 2:
                        last_action = self.history[-1]
                        prev_action = self.history[-2]
                        if (last_action.get("error") and prev_action.get("error") and
                            last_action.get("action") == prev_action.get("action") and
                            last_action.get("selector") == prev_action.get("selector")):
                            failure_guidance = f"\n\n⚠️ WARNING: The last action '{last_action.get('action')}' with selector '{last_action.get('selector')}' failed twice. Try a DIFFERENT approach:\n- Use a different selector from the available selectors\n- Use a different action type (e.g., 'type' instead of 'click_by_text')\n- Check if the element is visible in the page text\n"
                    
                    prompt = f"""You are a browser automation agent.
Task: {task_for_llm}
Current URL: {url}
Current Title: {title}

Page Text (first 2000 chars):
{page_text}

Detected Information:
{detected_info}

Interactive Elements (from accessibility tree):
{accessibility_info}

Available Selectors on Page:
{dom_selectors}

Last 3 Actions: {json.dumps(self._get_safe_history(3), indent=2)}
{step_status}
{failure_guidance}

CRITICAL RULES: 
- Focus ONLY on the next uncompleted step - don't jump ahead or go backwards
- Use the page text and available selectors to understand what's on the page
- If the information you need is already in the "Page Text" section above, you can report it directly using "done" action with reasoning
- After filling username AND password, you MUST click the login button
- For dropdowns, use "select" action with ONLY the <select> element selector and the option value
- For search boxes: use "type" action with input selector (like input[name="search"], #search, input[type="search"])
- Don't skip steps - complete each action in sequence
- If an action failed, try a different selector or approach - don't repeat the same failing action
- Use the EXACT selectors shown in "Available Selectors on Page" - don't guess!
- Read the page text carefully to understand the current state
- NEVER use :contains() or :has(text()) in CSS selectors - they're not valid! Use click_by_text instead
- If you need to extract text/data that's visible on the page, use extract_text/extract_table actions
- IMPORTANT: When ALL task steps are complete, you MUST use the "done" action to finish
- Do NOT repeat actions you've already completed - check the "Last 3 Actions" history
- If you're navigating back to pages you've already visited, you're probably done - use "done" action

Available actions:
- navigate: Go to a URL
- type: Fill a text input
- click: Click a button or link using CSS selector
- click_by_text: Click element by its visible text (more reliable than selectors)
- select: Select dropdown option
- scroll: Scroll page (direction: "up" | "down" | "top" | "bottom")
- hover: Hover over an element
- wait: Wait for seconds (value: number of seconds)
- extract_text: Extract text content from an element (selector required)
- get_coordinates: Get position and size of an element (selector required)
- extract_table: Extract data from HTML table (selector required, returns structured data)
- done: Task is complete

Respond with ONLY a JSON object:
{{
  "action": "navigate" | "click" | "click_by_text" | "type" | "select" | "scroll" | "hover" | "wait" | "extract_text" | "get_coordinates" | "extract_table" | "done",
  "selector": "css_selector (for click/type/select/hover/extract_text/get_coordinates/extract_table)",
  "text": "text to type (for type) OR visible text to click (for click_by_text)",
  "value": "option value (for select) OR direction (for scroll) OR seconds (for wait)",
  "url": "url (for navigate)",
  "reasoning": "why"
}}"""
                    
                    response = await llm.ainvoke([HumanMessage(content=prompt)])
                    result = response.content
                    
                    await self.manager.broadcast(json.dumps({"type": "log", "content": f"🤖 Step {step_num+1}: {result[:100]}..."}))
                    
                    # Parse response
                    try:
                        import re
                        # Temporarily replace {{PLACEHOLDER}} with __PLACEHOLDER__ for parsing
                        result_escaped = re.sub(r'\{\{(\w+)\}\}', r'__\1__', result)
                        
                        json_match = re.search(r'\{[^{}]*\}', result_escaped)
                        if json_match:
                            cmd = json.loads(json_match.group(0))
                        else:
                            cmd = json.loads(result_escaped)
                        
                        # Restore placeholders in parsed command
                        for key in ['text', 'value', 'reasoning']:
                            if key in cmd and cmd[key]:
                                cmd[key] = re.sub(r'__(\w+)__', r'{{\1}}', cmd[key])
                    except Exception as parse_error:
                        await self.manager.broadcast(json.dumps({"type": "log", "content": f"⚠️ Failed to parse: {str(parse_error)}, retrying..."}))
                        continue
                    
                    
                    action = cmd.get("action")
                    
                    # Store sanitized version in history BEFORE credential substitution
                    history_cmd = cmd.copy()
                    self.history.append(history_cmd)
                    
                    # Substitute placeholders with actual credentials for execution only
                    if vault_data:
                        for ref, creds in vault_data.items():
                            for key, value in creds.items():
                                placeholder = f"{{{{{key.upper()}}}}}"
                                # Substitute in all text fields of cmd (not history_cmd!)
                                if "text" in cmd and cmd["text"]:
                                    cmd["text"] = cmd["text"].replace(placeholder, value)
                                if "value" in cmd and cmd["value"]:
                                    cmd["value"] = cmd["value"].replace(placeholder, value)
                    
                    # Execute action (cmd now has actual credentials, history_cmd has placeholders)
                    try:
                        if action == "done":
                            await self.manager.broadcast(json.dumps({"type": "log", "content": f"✅ {cmd.get('reasoning')}"}))
                            
                            # Add done action to report with final result
                            try:
                                screenshot_bytes = await page.screenshot(timeout=5000)
                            except:
                                screenshot_bytes = None
                            report.add_step("DONE", self.history[-1], screenshot_bytes, cmd.get("reasoning", ""))
                            
                            task_success = True
                            break
                        elif action == "navigate":
                            await page.goto(cmd.get("url"))
                            await page.wait_for_load_state('networkidle', timeout=10000)
                            if not start_url:
                                start_url = cmd.get("url")
                            await self.manager.broadcast(json.dumps({"type": "log", "content": f"➡️ Navigated to {cmd.get('url')}"}))
                        elif action == "click":
                            selector = cmd.get("selector")
                            await page.click(selector, timeout=5000)
                            # Learn successful selector
                            domain = urlparse(page.url).netloc
                            self.memory.learn_selector(domain, "button", selector)
                            await self.manager.broadcast(json.dumps({"type": "log", "content": f"👆 Clicked {selector}"}))
                            # Wait for potential page navigation or content load
                            try:
                                await page.wait_for_load_state('networkidle', timeout=5000)
                                await asyncio.sleep(1)  # Extra wait for dynamic content
                            except:
                                await asyncio.sleep(1)  # Fallback wait
                        elif action == "click_by_text":
                            # Click element by visible text (more reliable)
                            text = cmd.get("text")
                            try:
                                # Try exact match first
                                await page.get_by_text(text, exact=True).click(timeout=5000)
                            except:
                                # Fall back to partial match
                                await page.get_by_text(text, exact=False).first.click(timeout=5000)
                            await self.manager.broadcast(json.dumps({"type": "log", "content": f"👆 Clicked element with text: {text}"}))
                            # Wait for potential page navigation
                            try:
                                await page.wait_for_load_state('networkidle', timeout=5000)
                                await asyncio.sleep(1)
                            except:
                                await asyncio.sleep(1)
                        elif action == "type":
                            selector = cmd.get("selector")
                            text_value = cmd.get("text")
                            # Substitute vault credentials if present
                            if vault_data:
                                text_value = self._substitute_credentials(text_value, vault_data)
                            await page.fill(selector, text_value, timeout=5000)
                            # Learn successful selector
                            domain = urlparse(page.url).netloc
                            self.memory.learn_selector(domain, "input", selector)
                            await self.manager.broadcast(json.dumps({"type": "log", "content": f"⌨️ Typed into {selector}"}))
                        elif action == "select":
                            # For select, we need to click the dropdown first, wait, then select
                            selector = cmd.get("selector")
                            value = cmd.get("value")
                            # Click to open dropdown
                            await page.click(selector, timeout=5000)
                            await asyncio.sleep(0.5)  # Wait for dropdown to open
                            # Now select the option
                            await page.select_option(selector, value, timeout=5000)
                            await self.manager.broadcast(json.dumps({"type": "log", "content": f"📋 Selected {value} in {selector}"}))
                        elif action == "scroll":
                            direction = cmd.get("value", "down")
                            if direction == "top":
                                await page.evaluate("window.scrollTo(0, 0)")
                            elif direction == "bottom":
                                await page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                            elif direction == "up":
                                await page.evaluate("window.scrollBy(0, -500)")
                            else:  # down
                                await page.evaluate("window.scrollBy(0, 500)")
                            await self.manager.broadcast(json.dumps({"type": "log", "content": f"📜 Scrolled {direction}"}))
                        elif action == "hover":
                            await page.hover(cmd.get("selector"), timeout=5000)
                            await self.manager.broadcast(json.dumps({"type": "log", "content": f"🖱️ Hovered over {cmd.get('selector')}"}))
                        elif action == "wait":
                            seconds = float(cmd.get("value", 2))
                            await asyncio.sleep(seconds)
                            await self.manager.broadcast(json.dumps({"type": "log", "content": f"⏳ Waited {seconds} seconds"}))
                        elif action == "extract_text":
                            # Extract text content from element
                            selector = cmd.get("selector")
                            element = await page.query_selector(selector)
                            if element:
                                text_content = await element.text_content()
                                # Store extracted text in the command result
                                cmd["extracted_data"] = {"text": text_content.strip()}
                                await self.manager.broadcast(json.dumps({
                                    "type": "log", 
                                    "content": f"📝 Extracted text from {selector}: {text_content[:100]}..."
                                }))
                                # Also broadcast the full extracted data
                                await self.manager.broadcast(json.dumps({
                                    "type": "extracted_data",
                                    "action": "extract_text",
                                    "selector": selector,
                                    "data": text_content.strip()
                                }))
                            else:
                                raise Exception(f"Element not found: {selector}")
                        elif action == "get_coordinates":
                            # Get element position and size
                            selector = cmd.get("selector")
                            element = await page.query_selector(selector)
                            if element:
                                bounding_box = await element.bounding_box()
                                if bounding_box:
                                    coords = {
                                        "x": bounding_box["x"],
                                        "y": bounding_box["y"],
                                        "width": bounding_box["width"],
                                        "height": bounding_box["height"]
                                    }
                                    cmd["extracted_data"] = coords
                                    await self.manager.broadcast(json.dumps({
                                        "type": "log",
                                        "content": f"📍 Coordinates for {selector}: x={coords['x']}, y={coords['y']}, w={coords['width']}, h={coords['height']}"
                                    }))
                                    await self.manager.broadcast(json.dumps({
                                        "type": "extracted_data",
                                        "action": "get_coordinates",
                                        "selector": selector,
                                        "data": coords
                                    }))
                                else:
                                    raise Exception(f"Could not get bounding box for: {selector}")
                            else:
                                raise Exception(f"Element not found: {selector}")
                        elif action == "extract_table":
                            # Extract structured data from HTML table
                            selector = cmd.get("selector")
                            table_data = await page.evaluate(f'''
                                (selector) => {{
                                    const table = document.querySelector(selector);
                                    if (!table) return null;
                                    
                                    const rows = Array.from(table.querySelectorAll('tr'));
                                    const data = [];
                                    
                                    // Extract headers
                                    const headerRow = rows[0];
                                    const headers = Array.from(headerRow.querySelectorAll('th, td')).map(cell => cell.textContent.trim());
                                    
                                    // Extract data rows
                                    for (let i = 1; i < rows.length; i++) {{
                                        const cells = Array.from(rows[i].querySelectorAll('td, th'));
                                        const rowData = {{}};
                                        cells.forEach((cell, index) => {{
                                            const header = headers[index] || `Column_${{index}}`;
                                            rowData[header] = cell.textContent.trim();
                                        }});
                                        data.push(rowData);
                                    }}
                                    
                                    return {{ headers, data }};
                                }}
                            ''', selector)
                            
                            if table_data:
                                cmd["extracted_data"] = table_data
                                row_count = len(table_data.get("data", []))
                                await self.manager.broadcast(json.dumps({
                                    "type": "log",
                                    "content": f"📊 Extracted table from {selector}: {row_count} rows, {len(table_data.get('headers', []))} columns"
                                }))
                                await self.manager.broadcast(json.dumps({
                                    "type": "extracted_data",
                                    "action": "extract_table",
                                    "selector": selector,
                                    "data": table_data
                                }))
                            else:
                                raise Exception(f"Table not found or empty: {selector}")
                        
                        # Record success
                        # Capture screenshot
                        try:
                            screenshot_bytes = await page.screenshot()
                        except:
                            screenshot_bytes = None
                            
                        # Add to report (use history entry with placeholders, not cmd with credentials!)
                        report.add_step(action, self.history[-1], screenshot_bytes, cmd.get("reasoning", ""))
                        
                        # Update the existing history entry (which has placeholders) with result
                        # Don't append cmd again as it contains actual credentials!
                        if self.history:
                            self.history[-1]["result"] = "success"
                            self.history[-1]["new_url"] = page.url
                        
                        consecutive_failures = 0  # Reset on success
                        await asyncio.sleep(1)  # Brief pause for stability
                    except Exception as e:
                        error_msg = str(e)
                        await self.manager.broadcast(json.dumps({"type": "log", "content": f"❌ Action failed: {error_msg}"}))
                        self.history.append({**cmd, "error": error_msg, "current_url": page.url})
                        consecutive_failures += 1  # Increment failure counter
                
                # Save task to memory
                self.memory.add_task(task, start_url or "unknown", task_success, self.history)
                
                # Generate reports
                await self.manager.broadcast(json.dumps({"type": "log", "content": "📊 Generating reports..."}))
                
                # Save DOCX report
                report_path = report.save()
                await self.manager.broadcast(json.dumps({"type": "log", "content": f"✅ Report saved: {report_path}"}))
                
                # Generate Python script
                script_path = report.generate_script(self.history)
                await self.manager.broadcast(json.dumps({"type": "log", "content": f"✅ Script saved: {script_path}"}))
                
                # Show task folder location
                await self.manager.broadcast(json.dumps({"type": "log", "content": f"📁 All files saved in: {report.task_folder}/"}))
                
                await browser.close()
                
                # Show appropriate completion message
                if task_success:
                    await self.manager.broadcast(json.dumps({"type": "log", "content": "🎉 Task completed successfully!"}))
                else:
                    await self.manager.broadcast(json.dumps({"type": "log", "content": "⚠️ Task stopped due to errors. Check the report for details."}))
             
        except Exception as e:
            logger.error(f"Error executing task: {e}", exc_info=True)
            await self.manager.broadcast(json.dumps({"type": "log", "content": f"❌ Error: {str(e)}"}))
            # Save failed task to memory
            self.memory.add_task(task, "unknown", False, self.history)
        finally:
            self.is_running = False

    def _parse_task_steps(self, task: str):
        """Parse task description into explicit steps"""
        steps = []
        lines = task.split('\n')
        
        for line in lines:
            line = line.strip()
            # Look for numbered steps or bullet points
            if line and len(line) > 0 and (line[0].isdigit() or line.startswith('-') or line.startswith('•')):
                # Clean up the step text
                step = line.lstrip('0123456789.-•) ').strip()
                if step and len(step) > 3:  # Ignore very short lines
                    steps.append(step)
        
        return steps
    
    def _check_step_completion_smart(self, step: str, history: list, page_text: str, url: str):
        """Smart step completion detection based on strong evidence"""
        step_lower = step.lower()
        
        # 1. LOGIN - Check if we're on inventory/products page
        if 'login' in step_lower or 'log in' in step_lower:
            if '/inventory' in url or 'products' in url.lower():
                return True
        
        # 2. SORT/FILTER - Check if select action was performed
        if ('sort' in step_lower or 'filter' in step_lower) and ('price' in step_lower or 'name' in step_lower):
            for action in history[-2:]:
                if action.get('action') == 'select' and action.get('result') == 'success':
                    return True
        
        # 3. ADD TO CART - Check cart badge count or add-to-cart clicks
        if 'add' in step_lower and 'cart' in step_lower:
            import re
            numbers = re.findall(r'\b(one|two|three|four|five|1|2|3|4|5|first two|first three)\b', step_lower)
            expected_count = 0
            if numbers:
                num_map = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 
                          'first two': 2, 'first three': 3, '1': 1, '2': 2, '3': 3, '4': 4, '5': 5}
                expected_count = num_map.get(numbers[0], 0)
            
            # Count successful add-to-cart clicks
            add_clicks = sum(1 for action in history if action.get('action') == 'click' 
                           and 'add-to-cart' in action.get('selector', '').lower() 
                           and action.get('result') == 'success')
            if expected_count > 0 and add_clicks >= expected_count:
                return True
        
        # 4. OPEN CART / VERIFY CART - Check if we're on cart page
        if ('open' in step_lower or 'verify' in step_lower) and 'cart' in step_lower:
            if '/cart' in url or 'your-cart' in url.lower():
                for action in history[-2:]:
                    if action.get('action') == 'click' and 'cart' in action.get('selector', '').lower():
                        return True
        
        # 5. LOGOUT - Check if we're back on login page
        if 'logout' in step_lower or 'log out' in step_lower:
            if url.endswith('/') or '/login' in url:
                for action in history[-3:]:
                    if action.get('action') == 'click' and 'logout' in action.get('selector', '').lower():
                        return True
        
        return False
    
    def _check_step_completion(self, step: str, history: list):
        """Check if a step is likely completed based on action history"""
        step_lower = step.lower()
        
        # Extract key action words from the step
        action_keywords = []
        if 'sort' in step_lower or 'filter' in step_lower:
            action_keywords = ['select', 'sort']
        elif 'add' in step_lower and 'cart' in step_lower:
            action_keywords = ['click', 'add', 'cart']
        elif 'login' in step_lower or 'log in' in step_lower:
            action_keywords = ['login', 'click']
        elif 'logout' in step_lower or 'log out' in step_lower:
            action_keywords = ['logout', 'click']
        elif 'open' in step_lower and 'cart' in step_lower:
            action_keywords = ['cart', 'click']
        elif 'verify' in step_lower:
            action_keywords = ['verify', 'check']
        else:
            # Generic check - need at least 2 keywords from step in reasoning
            action_keywords = [w for w in step_lower.split() if len(w) > 3][:3]
        
        # Check for successful actions with matching keywords
        matches = 0
        for action in history[-10:]:  # Only check recent history
            if action.get('result') == 'success':
                reasoning = action.get('reasoning', '').lower()
                action_type = action.get('action', '').lower()
                
                # Count keyword matches
                for keyword in action_keywords:
                    if keyword in reasoning or keyword in action_type:
                        matches += 1
        
        # Require at least 2 matches for completion
        return matches >= 2
    
    def _detect_vault_references(self, task: str):
        """Detect @vault.key references in task"""
        import re
        pattern = r'@vault\.([a-zA-Z0-9_]+)'
        matches = re.findall(pattern, task)
        return list(set(matches))  # Unique keys
    
    def _substitute_credentials(self, text: str, vault_data: dict):
        """Replace @vault.key with actual credentials"""
        import re
        
        def replacer(match):
            key = match.group(1)
            if key in vault_data:
                creds = vault_data[key]
                # Format credentials as text
                if isinstance(creds, dict):
                    return '\n'.join([f"- {k}: {v}" for k, v in creds.items()])
                return str(creds)
            return match.group(0)  # Keep original if not found
        
        return re.sub(r'@vault\.([a-zA-Z0-9_]+)', replacer, text)
    
    def _detect_page_info(self, page_text: str) -> str:
        """
        Automatically detect important information from page text like:
        - Version numbers
        - Build dates
        - Copyright info
        - System info
        """
        import re
        detected = []
        
        # Detect version patterns
        version_patterns = [
            r'(?:version|ver\.?|v)\s*:?\s*(\d+\.\d+(?:\.\d+)?(?:\.\d+)?)',
            r'(?:build|release)\s*:?\s*(\d+\.\d+(?:\.\d+)?)',
            r'(\d+\.\d+(?:\.\d+)?)\s*(?:version|release|build)',
        ]
        
        for pattern in version_patterns:
            matches = re.findall(pattern, page_text, re.IGNORECASE)
            for match in matches:
                if match not in [d.split(': ')[1] for d in detected if ': ' in d]:
                    # Find context around the version
                    context_match = re.search(rf'([^.!?\n]{{0,50}}{re.escape(match)}[^.!?\n]{{0,50}})', page_text, re.IGNORECASE)
                    if context_match:
                        context = context_match.group(1).strip()
                        detected.append(f"Version found: {context}")
        
        # Detect build dates
        date_pattern = r'(?:build|built|compiled|released)\s*:?\s*(\d{4}[-/.]\d{1,2}[-/.]\d{1,2})'
        date_matches = re.findall(date_pattern, page_text, re.IGNORECASE)
        for date in date_matches:
            detected.append(f"Build date: {date}")
        
        # Detect copyright with year
        copyright_pattern = r'Copyright\s*©?\s*(\d{4}(?:\s*-\s*\d{4})?)'
        copyright_matches = re.findall(copyright_pattern, page_text, re.IGNORECASE)
        if copyright_matches:
            detected.append(f"Copyright: {copyright_matches[0]}")
        
        if detected:
            return '\n'.join(detected)
        else:
            return "No version or build information detected"

    def stop(self):
        self.is_running = False
