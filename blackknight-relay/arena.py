"""Interactive, blind comparison of two configured local Relay aliases."""
import argparse
import json
import random
import time
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def compare(call, aliases, prompt, vote=input):
    if len(set(aliases)) != 2 or not prompt.strip():
        raise ValueError("Choose two different aliases and a nonempty prompt")
    available = {item["id"] for item in call("/models")["data"]}
    if not available.issuperset(aliases):
        raise ValueError("Both aliases must appear in Relay /v1/models")
    order = random.sample(aliases, 2)
    times = {}
    for label, alias in zip("AB", order):
        start = time.monotonic()
        result = call("/chat/completions", {
            "model": alias, "messages": [{"role": "user", "content": prompt}],
            "stream": False, "temperature": 0,
        })
        times[label] = time.monotonic() - start
        answer = result["choices"][0]["message"].get("content")
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("Incomplete comparison. No vote recorded")
        print(f"\n--- {label} ---")
        print("".join(c if c.isprintable() or c in "\n\t" else "?" for c in answer))
    choice = vote("\nPrefer A, B, tie or skip? ").strip().upper()
    if choice not in ("A", "B", "TIE", "SKIP"):
        choice = "SKIP"
    for label, alias in zip("AB", order):
        print(f"{label} = {alias} ({times[label]:.2f}s)")
    return order["AB".index(choice)] if choice in ("A", "B") else choice.lower()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("aliases", nargs=2)
    parser.add_argument("--port", type=int, default=18180)
    args = parser.parse_args()
    opener = build_opener(ProxyHandler({}), NoRedirect())

    def call(path, body=None):
        data = json.dumps(body).encode() if body else None
        request = Request(f"http://127.0.0.1:{args.port}/v1" + path, data=data,
                          headers={"Content-Type": "application/json"})
        with opener.open(request, timeout=600) as response:
            return json.load(response)

    try:
        print("Selection:", compare(call, args.aliases, input("Prompt for both models: ")))
    except (OSError, ValueError, KeyError, IndexError, TypeError, EOFError) as error:
        parser.exit(1, f"Arena stopped: {error}\n")


if __name__ == "__main__":
    main()
