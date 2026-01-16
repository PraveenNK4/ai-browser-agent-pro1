from docx import Document
from docx.shared import Inches
import os
import json
from datetime import datetime

class ReportGenerator:
    def __init__(self):
        self.doc = Document()
        self.doc.add_heading('Automation Execution Report', 0)
        self.start_time = datetime.now()
        self.steps = []
        
        # Create timestamped folder for this task execution
        timestamp = self.start_time.strftime('%Y%m%d_%H%M%S')
        self.task_folder = os.path.join("reports", f"task_{timestamp}")
        self.screenshots_dir = os.path.join(self.task_folder, "screenshots")
        
        # Create directories
        if not os.path.exists(self.task_folder):
            os.makedirs(self.task_folder)
        if not os.path.exists(self.screenshots_dir):
            os.makedirs(self.screenshots_dir)
        
        self.screenshot_count = 0

    def start_report(self, task):
        self.doc.add_paragraph(f"Task: {task}")
        self.doc.add_paragraph(f"Date: {self.start_time.strftime('%Y-%m-%d %H:%M:%S')}")


    def add_step(self, action, params, screenshot_bytes, reasoning):
        self.steps.append({"action": action, "params": params, "reasoning": reasoning})
        
        self.doc.add_heading(f"Step {len(self.steps)}: {action.upper()}", level=2)
        self.doc.add_paragraph(f"Reasoning: {reasoning}")
        self.doc.add_paragraph(f"Parameters: {json.dumps(params, indent=2)}")
        
        # Save screenshot to folder AND add to doc
        
        # Add extracted data if present
        if "extracted_data" in params:
            self.doc.add_paragraph("Extracted Data:", style='Heading 3')
            extracted = params["extracted_data"]
            if isinstance(extracted, dict):
                self.doc.add_paragraph(json.dumps(extracted, indent=2))
            else:
                self.doc.add_paragraph(str(extracted))
        
        if screenshot_bytes:
            self.screenshot_count += 1
            screenshot_filename = f"step_{self.screenshot_count:02d}_{action}.png"
            screenshot_path = os.path.join(self.screenshots_dir, screenshot_filename)
            
            # Save to file
            with open(screenshot_path, 'wb') as f:
                f.write(screenshot_bytes)
            
            # Add to doc
            import io
            image_stream = io.BytesIO(screenshot_bytes)
            try:
                self.doc.add_picture(image_stream, width=Inches(6))
                self.doc.add_paragraph(f"Screenshot saved: {screenshot_filename}", style='Caption')
            except Exception as e:
                self.doc.add_paragraph(f"[Screenshot Error: {e}]")

    def save(self):
        filename = f"report.docx"
        path = os.path.join(self.task_folder, filename)
        self.doc.save(path)
        return path

    def generate_script(self, history):
        # Check if any step uses credential placeholders
        uses_credentials = any(
            "{{USERNAME}}" in str(step.get("text", "")) or 
            "{{PASSWORD}}" in str(step.get("text", ""))
            for step in history
        )
        
        # Auto-detect vault key from history (look for @vault.KEY pattern)
        vault_key = None
        if uses_credentials:
            import re
            for step in history:
                # Check all string fields for @vault.KEY pattern
                for field in ['text', 'reasoning', 'url']:
                    if field in step and step[field]:
                        match = re.search(r'@vault\.([a-zA-Z0-9_]+)', str(step[field]))
                        if match:
                            vault_key = match.group(1)
                            break
                if vault_key:
                    break
        
        # Generate a standalone python script from action history
        lines = [
            "from playwright.sync_api import sync_playwright",
            "import time",
        ]
        
        # Only add vault loading if credentials are used
        if uses_credentials:
            lines.extend([
                "import sys",
                "import os",
                "",
                "# Add backend directory to path to import credential_vault",
                "sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))",
                "",
                "# Load credentials from vault (optional)",
                "CREDENTIALS = {}",
                "try:",
                "    from credential_vault import CredentialVault",
                "    ",
                "    # Use vault files from backend directory",
                "    backend_dir = os.path.join(os.path.dirname(__file__), '..', '..')",
                "    vault_file = os.path.join(backend_dir, 'credentials.vault')",
                "    key_file = os.path.join(backend_dir, '.vault_key')",
                "    vault = CredentialVault(vault_file=vault_file, key_file=key_file)",
                "    vault.unlock()",
                "    ",
                f"    # Auto-detected vault key from task",
                f"    VAULT_KEY = '{vault_key}'" if vault_key else "    VAULT_KEY = 'default'  # Change this to your vault key",
                "    creds = vault.retrieve(VAULT_KEY)",
                "    if creds:",
                "        CREDENTIALS = creds",
                "        print(f'✅ Loaded credentials from vault: {VAULT_KEY}')",
                "    else:",
                "        print(f'⚠️ Credentials not found in vault: {VAULT_KEY}')",
                "except Exception as e:",
                "    print(f'⚠️ Could not load vault: {e}')",
                "    print('💡 Tip: Manually replace {{USERNAME}} and {{PASSWORD}} in the script below')",
            ])
        
        lines.extend([
            "",
            "def run():",
            "    with sync_playwright() as p:",
            "        browser = p.chromium.launch(headless=False)",
            "        context = browser.new_context()",
            "        page = context.new_page()",
            ""
        ])
        
        for step in history:
            action = step.get("action")
            reasoning = step.get("reasoning", "")
            
            # Skip if no valid action, but include done reasoning as comment
            if not action:
                continue
            
            if action == "done":
                if reasoning:
                    lines.append(f"        # Task completed: {reasoning}")
                    # If reasoning mentions version, add extraction code
                    if "version" in reasoning.lower():
                        lines.append(f"        ")
                        lines.append(f"        # Extract version from page")
                        lines.append(f"        page_text = page.inner_text('body')")
                        lines.append(f"        import re")
                        lines.append(f"        # Look for version pattern like 'version 23.3' or 'Server version 23.3'")
                        lines.append(f"        version_match = re.search(r'version\\s+([\\d\\.]+)', page_text, re.IGNORECASE)")
                        lines.append(f"        if version_match:")
                        lines.append(f"            version = version_match.group(1)")
                        lines.append(f"            print(f'✅ Version detected: {{version}}')")
                        lines.append(f"        else:")
                        lines.append(f"            print('⚠️ Version not found in page')")
                continue
            
            lines.append(f"        # {reasoning}")
            
            if action == "navigate":
                url = step.get("url", "")
                if url:
                    lines.append(f'        page.goto("{url}")')
            elif action == "click" or action == "click_by_text":
                if action == "click":
                    selector = step.get("selector", "")
                    if selector:
                        lines.append(f'        page.click("{selector}")')
                else:  # click_by_text
                    text = step.get("text", "")
                    if text:
                        # Escape quotes in text
                        text = text.replace('"', '\\"')
                        lines.append(f'        page.get_by_text("{text}").click()')
            elif action == "type":
                selector = step.get("selector", "")
                text = step.get("text", "")
                if selector and text:
                    # Replace placeholders with vault lookups
                    if "{{USERNAME}}" in text:
                        lines.append(f'        page.fill("{selector}", CREDENTIALS.get("username", ""))')
                    elif "{{PASSWORD}}" in text:
                        lines.append(f'        page.fill("{selector}", CREDENTIALS.get("password", ""))')
                    else:
                        # Escape quotes in text
                        text = text.replace('"', '\\"')
                        lines.append(f'        page.fill("{selector}", "{text}")')
            elif action == "select":
                selector = step.get("selector", "")
                value = step.get("value", "")
                if selector and value:
                    lines.append(f'        page.click("{selector}")  # Open dropdown')
                    lines.append(f"        time.sleep(0.5)")
                    lines.append(f'        page.select_option("{selector}", "{value}")')
            elif action == "scroll":
                direction = step.get("value", "down")
                if direction == "top":
                    lines.append("        page.evaluate('window.scrollTo(0, 0)')")
                elif direction == "bottom":
                    lines.append("        page.evaluate('window.scrollTo(0, document.body.scrollHeight)')")
                elif direction == "up":
                    lines.append("        page.evaluate('window.scrollBy(0, -500)')")
                else:
                    lines.append("        page.evaluate('window.scrollBy(0, 500)')")
            elif action == "hover":
                selector = step.get("selector", "")
                if selector:
                    lines.append(f'        page.hover("{selector}")')
            elif action == "wait":
                seconds = step.get("value", "2")
                lines.append(f"        time.sleep({seconds})")
            elif action == "extract_text":
                selector = step.get("selector", "")
                if selector:
                    lines.append(f'        element = page.query_selector("{selector}")')
                    lines.append(f'        if element:')
                    lines.append(f'            extracted_text = element.text_content()')
                    lines.append(f'            print(f"Extracted text: {{extracted_text}}")')
                # If there's extracted data in the step, include it as a comment
                if "extracted_data" in step:
                    data = step["extracted_data"]
                    if isinstance(data, dict) and "text" in data:
                        lines.append(f'        # Result: {data["text"][:100]}...')
            elif action == "get_coordinates":
                selector = step.get("selector", "")
                if selector:
                    lines.append(f'        element = page.query_selector("{selector}")')
                    lines.append(f'        if element:')
                    lines.append(f'            box = element.bounding_box()')
                    lines.append(f'            print(f"Coordinates: x={{box[\\"x\\"]}}, y={{box[\\"y\\"]}}, w={{box[\\"width\\"]}}, h={{box[\\"height\\"]}}")')
                if "extracted_data" in step:
                    coords = step["extracted_data"]
                    lines.append(f'        # Result: x={coords.get("x")}, y={coords.get("y")}, w={coords.get("width")}, h={coords.get("height")}')
            elif action == "extract_table":
                selector = step.get("selector", "")
                if selector:
                    lines.append(f'        table_data = page.evaluate("""')
                    lines.append(f'            (selector) => {{')
                    lines.append(f'                const table = document.querySelector(selector);')
                    lines.append(f'                if (!table) return null;')
                    lines.append(f'                const rows = Array.from(table.querySelectorAll("tr"));')
                    lines.append(f'                const headers = Array.from(rows[0].querySelectorAll("th, td")).map(c => c.textContent.trim());')
                    lines.append(f'                const data = [];')
                    lines.append(f'                for (let i = 1; i < rows.length; i++) {{')
                    lines.append(f'                    const cells = Array.from(rows[i].querySelectorAll("td, th"));')
                    lines.append(f'                    const row = {{}};')
                    lines.append(f'                    cells.forEach((cell, idx) => {{ row[headers[idx]] = cell.textContent.trim(); }});')
                    lines.append(f'                    data.push(row);')
                    lines.append(f'                }}')
                    lines.append(f'                return {{ headers, data }};')
                    lines.append(f'            }}')
                    lines.append(f'        """, "{selector}")')
                    lines.append(f'        print(f"Table data: {{table_data}}")')
                if "extracted_data" in step:
                    table = step["extracted_data"]
                    lines.append(f'        # Result: {len(table.get("data", []))} rows extracted')
            
            lines.append("        time.sleep(1)")

        lines.append("")
        lines.append("        browser.close()")
        lines.append("")
        lines.append("if __name__ == '__main__':")
        lines.append("    run()")
        
        script_filename = f"automation_script.py"
        script_path = os.path.join(self.task_folder, script_filename)
        
        with open(script_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines))
            
        return script_path
