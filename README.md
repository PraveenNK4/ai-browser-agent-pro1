# AI Browser Agent Pro

An intelligent web automation system powered by local Ollama LLMs that dynamically generates and executes Playwright scripts with secure credential management.

## 🌟 Features

- **🤖 AI-Powered Automation**: Uses local Ollama LLMs (qwen2.5:14b, gpt-oss:20b) to understand natural language tasks
- **🔐 Secure Credential Management**: Encrypted vault system with zero LLM exposure
- **📊 Comprehensive Reporting**: Generates DOCX reports, Python scripts, and screenshots
- **🎯 Smart Element Detection**: Automatic version detection and data extraction
- **🔄 Self-Correction**: Detects repeated failures and tries alternative approaches
- **📝 Runnable Scripts**: Generated scripts can be executed standalone with vault integration

## 📋 Prerequisites

- Python 3.8+
- Node.js (for Playwright)
- Ollama installed locally
- Supported Ollama models: `qwen2.5:14b` or `gpt-oss:20b`

## 🚀 Installation

### 1. Clone the Repository

```bash
git clone <your-repo-url>
cd "New folder (7)"
```

### 2. Install Python Dependencies

```bash
cd backend
pip install -r requirements.txt
```

### 3. Install Playwright Browsers

```bash
playwright install chromium
```

### 4. Install and Configure Ollama

**Download Ollama:**
- Visit https://ollama.ai
- Download and install for your OS

**Pull Required Models:**
```bash
ollama pull qwen2.5:14b
# OR
ollama pull gpt-oss:20b
```

### 5. Configure Environment

Create `.env` file in `backend/` directory:

```env
OLLAMA_MODEL=gpt-oss:20b
```

## 🔐 Credential Vault Setup

### Initialize Vault

```bash
cd backend
python credential_vault.py add
```

**Follow the prompts:**
```
Enter credential name: otcs
Field name (e.g., 'username', 'password'): username
username: otadmin@otds.admin
Field name: password
password: ****
Field name: (press Enter to finish)
```

### Manage Credentials

**List stored credentials:**
```bash
python credential_vault.py list
```

**Retrieve credentials:**
```bash
python credential_vault.py get otcs
```

**Delete credentials:**
```bash
python credential_vault.py delete otcs
```

## 🎮 Usage

### Start the Backend Server

```bash
cd backend
python main.py
```

Server starts on `http://localhost:8000`

### Open Web Interface

Open `frontend/index.html` in your browser or navigate to `http://localhost:8000`

### Run Tasks

**Example 1: OTCS Login & Version Extraction**
```
Navigate to http://otcsvm.otxlab.net:8080/OTCS/cs.exe?
Log in with credentials: @vault.otcs
After login, extract the version number.
```

**Example 2: YouTube Video Search**
```
Go to youtube.com
Search for "Jeet Ke Kareeb , Fateh Se Door!"
Play the first video
Wait 30 seconds
```

**Example 3: Generic Web Automation**
```
Navigate to https://example.com
Click on "About"
Extract all text from the page
```

## 📁 Project Structure

```
.
├── backend/
│   ├── main.py                    # FastAPI server
│   ├── agent_engine.py            # Core AI agent logic
│   ├── llm_provider.py            # Ollama LLM integration
│   ├── credential_vault.py        # Encrypted credential storage
│   ├── agent_memory.py            # Task memory & learning
│   ├── reporting.py               # Report & script generation
│   ├── requirements.txt           # Python dependencies
│   ├── credentials.vault          # Encrypted credentials (auto-created)
│   └── .vault_key                 # Encryption key (auto-created)
├── frontend/
│   └── index.html                 # Web UI
└── reports/                       # Generated reports (auto-created)
    └── task_YYYYMMDD_HHMMSS/
        ├── report.docx            # Task report
        ├── automation_script.py   # Runnable script
        └── screenshots/           # Step screenshots
```

## 🔧 Configuration

### Change LLM Model

Edit `backend/.env`:
```env
OLLAMA_MODEL=qwen2.5:14b
# OR
OLLAMA_MODEL=gpt-oss:20b
```

**Model Recommendations:**
- `gpt-oss:20b`: Better for complex tasks (YouTube, dynamic sites)
- `qwen2.5:14b`: Faster, good for simple tasks

### Adjust Timeouts

Edit `backend/agent_engine.py`:
```python
await page.fill(selector, text_value, timeout=5000)  # 5 seconds
```

## 🎯 Generated Scripts

Scripts are saved in `reports/task_YYYYMMDD_HHMMSS/automation_script.py`

### Run Generated Scripts

```bash
cd "New folder (7)"
python backend/reports/task_20260116_XXXXXX/automation_script.py
```

**Scripts automatically:**
- ✅ Load credentials from vault
- ✅ Execute all automation steps
- ✅ Extract and print results
- ✅ Handle errors gracefully

## 🔒 Security Features

### Credential Protection

- **Zero LLM Exposure**: LLM only sees placeholders (`{{USERNAME}}`, `{{PASSWORD}}`)
- **Encrypted Storage**: Credentials encrypted with Fernet (AES-128)
- **Secure Scripts**: Generated scripts use vault, never hardcode credentials
- **Clean Reports**: Reports show placeholders, not actual credentials

### Vault Security

- Encryption key stored in `.vault_key`
- Master password required to unlock vault
- Credentials never logged or exposed

## 📊 Extraction Features

### Extract Text
```
Extract text from element with class "version-info"
```

### Get Coordinates
```
Get coordinates of the login button
```

### Extract Tables
```
Extract table data from the pricing table
```

## 🐛 Troubleshooting

### Vault Not Found Error

**Problem:** Script can't find `credential_vault.py`

**Solution:** Run from project root:
```bash
cd "New folder (7)"
python backend/reports/task_XXXXXX/automation_script.py
```

### Invalid Credentials Error

**Problem:** Login fails despite correct credentials

**Solution:**
1. Check vault: `python credential_vault.py get otcs`
2. Verify no trailing spaces in credentials
3. Re-add credentials: `python credential_vault.py delete otcs` then `add`

### Model Not Found

**Problem:** `Error: model not found`

**Solution:**
```bash
ollama pull gpt-oss:20b
```

### Repeated Failures

**Problem:** Agent keeps trying same failing action

**Solution:** Use more explicit task description:
```
# Instead of:
Search for "query"

# Use:
Type "query" into the search input box
Click the search button
```

## 🤝 Contributing

1. Fork the repository
2. Create feature branch: `git checkout -b feature-name`
3. Commit changes: `git commit -am 'Add feature'`
4. Push to branch: `git push origin feature-name`
5. Submit pull request

## 📝 License

MIT License - see LICENSE file for details

## 🙏 Acknowledgments

- **Playwright**: Browser automation framework
- **Ollama**: Local LLM runtime
- **Langchain**: LLM integration framework
- **FastAPI**: Web framework

## 📞 Support

For issues and questions:
- Create an issue on GitHub
- Check existing documentation
- Review generated reports for debugging

---

**Made with ❤️ using AI and Playwright**
