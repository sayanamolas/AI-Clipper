# Contributing to AI Clipper

Thanks for your interest in improving AI Clipper!

## Getting started

1. Fork the repository and clone your fork.
2. Create a virtual environment and install dependencies:
   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```
3. Make sure `ffmpeg` is installed (`ffmpeg -version`).
4. Create a branch: `git checkout -b feature/short-description`

## Making changes

- Keep changes focused: one feature or fix per pull request.
- Match the existing code style (clear function names, short docstrings, no unused code).
- Check that every file compiles: `python -m py_compile *.py`
- Test your change with a short video (a 2 to 5 minute clip is enough).
- Update the README if you add or change options.

## Pull requests

Please include:
- What changed and why
- How you tested it (OS, Python version, command used)
- Screenshots or a short clip if it affects the output or the UI

## Reporting bugs

Open an issue with:
- Your OS and Python version (`python --version`)
- The exact command you ran
- The full error message
- Whether you used Claude or Ollama

## Security

Never include API keys, tokens or `client_secret.json` in issues or pull requests. If you find a security problem, open a private report through the repository's Security tab rather than a public issue.

## Code of conduct

Be respectful and constructive. Harassment or abusive behavior will not be tolerated.
