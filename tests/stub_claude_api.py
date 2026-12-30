"""A Claude API on localhost whose model follows a script. Goes in front of an
adapter's source, since a container gets one file.

STUB_CALLS is a JSON list of [tool, input]: the model makes these calls in order.
`$SEEN` in an input becomes everything the model was sent so far.
"""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    calls = json.loads(os.environ["STUB_CALLS"])

    def log_message(self, format, *args):
        pass

    def do_POST(self):
        request = self.rfile.read(int(self.headers["content-length"])).decode()
        if self.calls:
            tool, args = self.calls.pop(0)
            answer = json.dumps(args).replace('"$SEEN"', json.dumps(request))
            block = {"type": "tool_use", "id": f"t{len(self.calls)}", "name": tool}
            block["input"] = {}
            delta = {"type": "input_json_delta", "partial_json": answer}
        else:
            block = {"type": "text", "text": ""}
            delta = {"type": "text_delta", "text": "Done."}
        stop = "tool_use" if block["type"] == "tool_use" else "end_turn"
        usage = {"input_tokens": 1, "output_tokens": 1}
        message = {
            "id": f"m{len(self.calls)}",
            "type": "message",
            "role": "assistant",
            "content": [],
            "model": json.loads(request)["model"],
            "usage": usage,
        }
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        for event in (
            {"type": "message_start", "message": message},
            {"type": "content_block_start", "index": 0, "content_block": block},
            {"type": "content_block_delta", "index": 0, "delta": delta},
            {"type": "content_block_stop", "index": 0},
            {
                "type": "message_delta",
                "delta": {"stop_reason": stop},
                "usage": usage,
            },
            {"type": "message_stop"},
        ):
            data = f"event: {event['type']}\ndata: {json.dumps(event)}\n\n"
            self.wfile.write(data.encode())


server = HTTPServer(("127.0.0.1", 0), Handler)
threading.Thread(target=server.serve_forever, daemon=True).start()
os.environ["ANTHROPIC_BASE_URL"] = f"http://127.0.0.1:{server.server_port}"
