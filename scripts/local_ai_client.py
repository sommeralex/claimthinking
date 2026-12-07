#!/usr/bin/env python3
"""Standalone loopback client for the opt-in public demo pilot."""

from __future__ import annotations

import argparse
import http.client
import json
import re
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


HOST = "127.0.0.1"
PUBLIC_SITE = "https://claimthinking.vercel.app"
PAIR_SECONDS = 120
SESSION_SECONDS = 600
DEMO_QUESTION = (
    "In the fictional Exoplanet S-42 project, one explanation is a planet transit and another "
    "is a background eclipsing binary. What single observation could help distinguish them? "
    "Give a short answer in plain language. Label it as a suggestion and do not invent evidence."
)


class ClientError(Exception):
    """A message that can be shown without exposing request or configuration details."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class LocalOllama:
    def __init__(self, port):
        self.port = port

    def _request(self, method, path, body=None, timeout=4):
        connection = http.client.HTTPConnection(HOST, self.port, timeout=timeout)
        try:
            data = json.dumps(body).encode() if body is not None else None
            connection.request(method, path, body=data, headers={"Content-Type": "application/json"})
            response = connection.getresponse()
            if response.status != 200:
                raise ClientError(502, "Ollama rejected the request. Check that the selected model is available.")
            raw = response.read(2_000_001)
            if len(raw) > 2_000_000:
                raise ClientError(502, "Ollama returned too much data.")
            result = json.loads(raw)
            if not isinstance(result, dict):
                raise ValueError("Expected an object")
            return result
        except (OSError, ValueError, http.client.HTTPException):
            raise ClientError(502, "Could not read a reply from Ollama. Check that Ollama is running.") from None
        finally:
            connection.close()

    def models(self):
        result = self._request("GET", "/api/tags")
        installed = result.get("models")
        if not isinstance(installed, list):
            raise ClientError(502, "Ollama did not return its model list.")
        models = []
        for item in installed:
            if not isinstance(item, dict):
                continue
            name = item.get("name")
            if not isinstance(name, str) or not 0 < len(name) <= 200:
                continue
            if name.endswith(("-cloud", ":cloud")) or item.get("remote_host") or item.get("remote_model"):
                continue
            try:
                details = self._request("POST", "/api/show", {"model": name})
            except ClientError:
                continue  # An installed entry may have been removed while the list was read.
            if details.get("remote_host") or details.get("remote_model"):
                continue
            capabilities = details.get("capabilities")
            if isinstance(capabilities, list) and "completion" in capabilities:
                models.append(name)
        return models

    def answer(self, model):
        result = self._request("POST", "/api/chat", {
            "model": model,
            "messages": [{"role": "user", "content": DEMO_QUESTION}],
            "options": {"num_predict": 180},
            "stream": False,
            "think": False,
        }, timeout=90)
        message = result.get("message")
        answer = message.get("content") if isinstance(message, dict) else None
        if not isinstance(answer, str) or not answer.strip():
            raise ClientError(502, "The model returned an empty reply.")
        return answer.strip()[:4000]


class PilotServer(ThreadingHTTPServer):
    def __init__(self, port, website_origin, ollama):
        super().__init__((HOST, port), PilotHandler)
        self.website_origin = website_origin
        self.ollama = ollama
        self.pending = None
        self.active = None
        self.state_lock = threading.Lock()
        self.model_lock = threading.Lock()

    @property
    def host_header(self):
        return f"{HOST}:{self.server_port}"

    def new_pending(self):
        token = secrets.token_urlsafe(32)
        with self.state_lock:
            self.pending = (token, time.monotonic() + PAIR_SECONDS)
        return token

    @staticmethod
    def _valid(record, token):
        return record is not None and record[0] == token and time.monotonic() < record[1]

    def pair(self, token):
        with self.state_lock:
            if not self._valid(self.pending, token):
                raise ClientError(403, "Open a fresh connection from the website.")
        models = self.ollama.models()
        if not models:
            raise ClientError(409, "Install a local chat model in Ollama, then try again.")
        with self.state_lock:
            if not self._valid(self.pending, token):
                raise ClientError(403, "Open a fresh connection from the website.")
            self.pending = None
            self.active = (token, time.monotonic() + SESSION_SECONDS, frozenset(models))
        return models

    def ask(self, token, body):
        with self.state_lock:
            if not self._valid(self.active, token):
                raise ClientError(403, "The connection ended. Connect the client again.")
            if set(body) != {"model", "question"} or body["question"] != "observation" or not isinstance(body["model"], str):
                raise ClientError(400, "Choose the public example question.")
            if body["model"] not in self.active[2]:
                raise ClientError(400, "Choose a model from the approved list.")
        if not self.model_lock.acquire(blocking=False):
            raise ClientError(409, "The local model is already answering a question.")
        try:
            answer = self.ollama.answer(body["model"])
            with self.state_lock:
                if not self._valid(self.active, token):
                    raise ClientError(403, "The connection ended during the request.")
            return answer
        finally:
            self.model_lock.release()

    def disconnect(self, token):
        with self.state_lock:
            if self._valid(self.active, token):
                self.active = None


class PilotHandler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def _send(self, status, body, content_type, **headers):
        data = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(data)

    def _json(self, status, data):
        self._send(status, json.dumps(data), "application/json; charset=utf-8")

    def do_GET(self):
        if self.headers.get("Host") != self.server.host_header or self.path != "/":
            self._json(404, {"error": "Page unavailable."})
            return
        nonce = secrets.token_urlsafe(24)
        config = json.dumps({"website": self.server.website_origin, "token": self.server.new_pending()})
        page = CLIENT_PAGE.replace("__CONFIG__", config).replace("__NONCE__", nonce)
        self._send(200, page, "text/html; charset=utf-8", **{
            "Content-Security-Policy": (
                f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'nonce-{nonce}'; "
                "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
            ),
        })

    def do_POST(self):
        if (
            self.headers.get("Host") != self.server.host_header
            or self.headers.get("Origin") != f"http://{self.server.host_header}"
            or self.headers.get_content_type() != "application/json"
        ):
            self._json(403, {"error": "Approve the connection in the local client."})
            return
        token = self.headers.get("X-Claimthinking-Client")
        if not token:
            self._json(403, {"error": "Open a fresh connection from the website."})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 < length <= 2048:
                raise ValueError("Invalid request length")
            self.connection.settimeout(4)
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("Expected an object")
            if self.path == "/pair" and not body:
                self._json(200, {"models": self.server.pair(token)})
            elif self.path == "/ask":
                self._json(200, {"answer": self.server.ask(token, body)})
            elif self.path == "/disconnect" and not body:
                self.server.disconnect(token)
                self._json(200, {"connected": False})
            else:
                self._json(404, {"error": "Operation unavailable."})
        except ClientError as error:
            self._json(error.status, {"error": str(error)})
        except (ValueError, OSError):
            self._json(400, {"error": "Invalid request."})


CLIENT_PAGE = """<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Claimthinking local client</title>
<style nonce="__NONCE__">
  :root { color-scheme: light dark; font: 16px system-ui, sans-serif; }
  body { max-width: 32rem; margin: 24px auto; padding: 0 16px; }
  h1 { font-size: 20px; }
  button { min-height: 38px; border-radius: 8px; padding: 0 12px; font: inherit; }
  button[aria-busy="true"]::before { content: "◌"; margin-right: 6px; animation: spin 0.8s linear infinite; display: inline-block; }
  @keyframes spin { to { transform: rotate(360deg); } }
  @media (prefers-reduced-motion: reduce) { button[aria-busy="true"]::before { animation: none; } }
  #status { font-size: 14px; }
</style>
<main>
  <h1>Connect Claimthinking to Ollama</h1>
  <p>Allow <strong id="website"></strong> to list your local models and ask the public demo question.</p>
  <button id="approve" type="button" disabled>Allow connection</button>
  <button id="disconnect" type="button" hidden>Disconnect</button>
  <p id="status" role="status">Open this window from the Claimthinking website to connect.</p>
</main>
<script nonce="__NONCE__">
  const config = __CONFIG__;
  const byId = (id) => document.getElementById(id);
  const status = byId("status");
  const approve = byId("approve");
  const disconnect = byId("disconnect");
  const website = window.opener;
  let session;
  let connected = false;
  byId("website").textContent = config.website;
  const send = (type, data = {}) => website?.postMessage({ type, session, ...data }, config.website);
  async function request(path, body = {}) {
    const response = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Claimthinking-Client": config.token },
      body: JSON.stringify(body),
    });
    const result = await response.json();
    if (!response.ok) throw Object.assign(new Error(result.error), { status: response.status });
    return result;
  }
  async function disconnectClient() {
    connected = false;
    disconnect.hidden = true;
    status.textContent = "Disconnected. Connect again from the website to start a new session.";
    try { await request("/disconnect"); }
    catch { status.textContent = "The client service could not be reached. This window is disconnected."; }
    finally { send("ct-client-disconnected"); }
  }
  window.addEventListener("message", async (event) => {
    if (event.origin !== config.website || event.source !== website) return;
    const message = event.data;
    if (message?.type === "ct-client-pair" && !session && /^[a-f0-9-]{36}$/.test(message.session)) {
      session = message.session;
      approve.disabled = false;
      status.textContent = "Approve the request to connect this tab. The connection lasts 10 minutes.";
    } else if (connected && message?.session === session && message.type === "ct-client-disconnect") {
      await disconnectClient();
    } else if (connected && message?.session === session && message.type === "ct-client-ask") {
      try {
        const result = await request("/ask", { model: message.model, question: message.question });
        if (connected) send("ct-client-answer", { answer: result.answer });
      } catch (error) {
        if (connected) send("ct-client-error", { error: error.message, status: error.status });
      }
    }
  });
  approve.addEventListener("click", async () => {
    approve.disabled = true;
    approve.textContent = "Checking Ollama…";
    approve.setAttribute("aria-busy", "true");
    const started = Date.now();
    const clock = setInterval(() => {
      const seconds = Math.floor((Date.now() - started) / 1000);
      if (seconds >= 2) approve.textContent = `Checking Ollama… ${seconds} s`;
    }, 500);
    try {
      const { models } = await request("/pair");
      connected = true;
      approve.hidden = true;
      disconnect.hidden = false;
      status.textContent = "Connected. Return to the website and keep this window open.";
      send("ct-client-connected", { models });
    } catch (error) {
      approve.disabled = false;
      status.textContent = error.message;
      send("ct-client-pair-error", { error: error.message });
    } finally {
      clearInterval(clock);
      approve.removeAttribute("aria-busy");
      approve.textContent = "Allow connection";
    }
  });
  disconnect.addEventListener("click", disconnectClient);
  send("ct-client-ready");
</script></html>
"""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--ollama-port", type=int, default=11434)
    parser.add_argument("--website-origin", default=PUBLIC_SITE)
    args = parser.parse_args(argv)
    origin = args.website_origin
    development = re.fullmatch(r"https?://127\.0\.0\.1:(\d{1,5})", origin)
    if origin != PUBLIC_SITE and not (development and 0 < int(development[1]) <= 65535):
        parser.error("Use the public Claimthinking address or a loopback test site.")
    if not 0 <= args.port <= 65535 or not 1 <= args.ollama_port <= 65535:
        parser.error("Invalid port.")
    with PilotServer(args.port, origin, LocalOllama(args.ollama_port)) as server:
        print(f"Claimthinking client ready at http://{server.host_header}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
