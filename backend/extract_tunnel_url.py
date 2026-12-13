import pathlib
import re
import sys


def extract():
    log_path = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(".run/cloudflared.log")
    out_path = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else pathlib.Path(".run/tunnel_url.txt")
    if not log_path.exists():
        return
    text = log_path.read_text(encoding="utf-8", errors="ignore")
    match = re.search(r"https://[a-zA-Z0-9-]+\.trycloudflare\.com", text)
    if match:
        url = match.group(0).strip()
        out_path.write_text(url, encoding="utf-8")
        print(url)


if __name__ == "__main__":
    extract()
