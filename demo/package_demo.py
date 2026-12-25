"""
Collects the public demo in demo/dist, ready to upload.

Only the files listed here are copied, so private files (.env, your data,
reports) can never end up online.
"""
import os
import shutil
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "demo", "dist")
SOURCES = ["agents", "decision", "eval", "sandbox", "prompts",
           "backend/answers.py", "demo/public_app.py", "data/sample.csv",
           "config.py", "graph.py", "question_parser.py", "state.py"]
KEEP = {".vercel"}   # the link to the Vercel project


def main():
    os.makedirs(OUT, exist_ok=True)
    for name in set(os.listdir(OUT)) - KEEP:
        path = os.path.join(OUT, name)
        shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    
    tracked = subprocess.run(["git", "ls-files", *SOURCES], cwd=ROOT, check=True,
                             capture_output=True, text=True).stdout.splitlines()
    for name in tracked:
        target = os.path.join(OUT, name)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(os.path.join(ROOT, name), target)
    
    shutil.copy2(os.path.join(ROOT, "demo", "requirements.txt"), OUT)
    shutil.copy2(os.path.join(ROOT, "demo", "vercel.json"), OUT)
    with open(os.path.join(OUT, ".python-version"), "w") as f:
        f.write("3.13\n")
    with open(os.path.join(OUT, "app.py"), "w") as f:
        f.write("from demo.public_app import app\n")
    
    subprocess.run("npm run build -- --base=/ --outDir ../demo/dist/public --emptyOutDir",
                   cwd=os.path.join(ROOT, "frontend"), shell=True, check=True,
                   env={**os.environ, "VITE_DEMO": "1"})
    print(f"Ready: {OUT}")


if __name__ == "__main__":
    main()
