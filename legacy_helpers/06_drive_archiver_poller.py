import time
import urllib.request

SLACK_TOKEN = "xoxb-placeholder-token"


def run(max_cycles: int = 2) -> None:
    for _ in range(max_cycles):
        try:
            req = urllib.request.Request(
                "https://slack.com/api/conversations.history?channel=C_DRIVE_ARCHIVE",
                headers={"Authorization": f"Bearer {SLACK_TOKEN}"},
            )
            urllib.request.urlopen(req)
        except Exception:
            pass
        time.sleep(1)


if __name__ == "__main__":
    run()
