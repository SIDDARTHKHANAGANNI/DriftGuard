from pathlib import Path
# fix escaped quotes in docker-compose.yml and Makefile and other config files
for p in [Path(r"D:\Projects\llmgate\driftguard\docker-compose.yml"), Path(r"D:\Projects\llmgate\driftguard\Makefile"), Path(r"D:\Projects\llmgate\driftguard\.env.example")]:
    t = p.read_text(encoding="utf-8")
    if '\\"' in t:
        p.write_text(t.replace('\\"','"'), encoding='utf-8')
        print('fixed', p.name)
# also check all yml/md
for p in Path(r"D:\Projects\llmgate\driftguard").rglob("*"):
    if p.is_file() and p.suffix in {".yml",".yaml",".md",".toml",".ini",".sh"}:
        t = p.read_text(encoding="utf-8", errors="ignore")
        if '\\"' in t:
            p.write_text(t.replace('\\"','"'), encoding='utf-8')
            print('fixed', p)
