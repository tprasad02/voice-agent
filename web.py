"""Talk to the agent from your browser instead of a phone.

The page speaks the same messages Twilio does (start, media, clear, stop),
so the agent code in main.py runs unchanged.
"""
import asyncio
import json
from pathlib import Path

import websockets

import database
import main

PORT = 8000
URL = f"http://localhost:{PORT}"
PAGE = Path(__file__).with_name("index.html")

_handle_text_message = main.handle_text_message


async def handle_text_message(decoded, browser_ws, sts_ws, streamsid):
    """Do what the agent normally does, then show the event on the page too."""
    await _handle_text_message(decoded, browser_ws, sts_ws, streamsid)
    await browser_ws.send(json.dumps({"event": "log", "data": decoded}))


main.handle_text_message = handle_text_message


def serve_page(connection, request):
    if request.path == "/ws":
        return None  # carry on with the WebSocket handshake
    if request.path == "/":
        body, content_type = PAGE.read_text(), "text/html; charset=utf-8"
    elif request.path == "/calendar":
        body, content_type = json.dumps(database.calendar()), "application/json"
    else:
        return connection.respond(404, "Not found\n")
    response = connection.respond(200, body)
    del response.headers["Content-Type"]
    response.headers["Content-Type"] = content_type
    return response


async def run():
    database.setup()
    # origins: stop other websites you visit from using your agent and its credit.
    async with websockets.serve(main.twilio_handler, "localhost", PORT,
                                process_request=serve_page, origins=[URL]):
        print(f"Open {URL} in your browser. Press Control+C to stop.")
        await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(run())
