# Contributing to SpinForge AI

Thank you for considering a contribution.

## Workflow

1. Fork the repository.
2. Create a branch with a clear name.
3. Make focused changes.
4. Run local verification.
5. Commit with a clear message.
6. Push your branch.
7. Open a pull request.

## Local Verification

```bash
pip install -r requirements.txt
python -m compileall app.py utils
python -c "import app; print('import ok')"
```

## Pull Request Guidelines

- Keep pull requests focused.
- Explain the problem and solution.
- Include screenshots for UI changes.
- Mention any FFmpeg, OpenCV, or rembg behavior changes.

## Code Style

- Prefer clear, small functions.
- Validate user input server-side.
- Do not commit generated uploads or outputs.
- Keep object rendering centered and deterministic.
