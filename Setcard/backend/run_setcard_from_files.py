import json
from app.openai_client import generate_replacements_via_openai

def main():
    with open("profile_blocks.json", "r", encoding="utf-8") as f:
        profile_blocks = json.load(f)

    with open("job.txt", "r", encoding="utf-8") as f:
        job_text = f.read()

    out = generate_replacements_via_openai(profile_blocks, job_text)
    print(json.dumps(out, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
