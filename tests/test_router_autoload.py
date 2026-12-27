#!/usr/bin/env python3
"""Automated tests for QWRT PS5 Jailbreak Router Autoload Directory Mode (v2.2.0).

Covers:
1. Pure-Shell CGI /payloads/list and /payloads/<name> (natural sort, strict elfldr headers,
   atomic served receipt counter, live reload, security traversal/symlink rejections).
2. ps5block CLI router library commands (jb-payload-save, jb-payload-delete, jb-payload-send).
3. Frontend & LuCI JS syntax, exploit handoff hooks, and zero-gradient UI invariant.
"""
import json
import os
import re
import stat
import subprocess
import tarfile
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
JB_HTTP_SCRIPT = REPO_ROOT / "src/usr/libexec/ps5block/jb-http"
PS5BLOCK_SCRIPT = REPO_ROOT / "src/usr/sbin/ps5block"
LUCI_MAIN_JS = REPO_ROOT / "src/www/luci-static/resources/view/ps5block/main.js"
INDEX_HTML = REPO_ROOT / "jb-host/www/index.html"
INJECT_HTML = REPO_ROOT / "jb-host/www/inject.html"
ELNINO_JS = REPO_ROOT / "jb-host/www/elnino/src/main.js"
RELAPSE_JS = REPO_ROOT / "jb-host/www/relapse/src/main.js"


def parse_cgi_response(raw_stdout: bytes) -> tuple[str, dict[str, str], bytes]:
    sep = b"\r\n\r\n"
    idx = raw_stdout.find(sep)
    if idx == -1:
        sep = b"\n\n"
        idx = raw_stdout.find(sep)
    if idx == -1:
        raise AssertionError(f"Missing CGI header/body separator in output: {raw_stdout[:200]!r}")

    header_block = raw_stdout[:idx].decode("utf-8", errors="replace")
    body = raw_stdout[idx + len(sep) :]
    headers: dict[str, str] = {}
    status = ""
    for line in header_block.splitlines():
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        k_lower = key.strip().lower()
        v_clean = val.strip()
        if k_lower == "status":
            status = v_clean
        else:
            headers[k_lower] = v_clean
    return status, headers, body


class TestJbHttpPayloadApi(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory(prefix="ps5jb-cgi-test-")
        self.base = Path(self.tmpdir.name)
        self.jb_root = self.base / "www"
        self.payload_dir = self.base / "payloads"
        self.served_dir = self.base / "served"
        self.env_file = self.base / "jb-host.env"

        self.jb_root.mkdir()
        self.payload_dir.mkdir()
        self.served_dir.mkdir()
        (self.jb_root / "index.html").write_text("<html>ok</html>", encoding="utf-8")
        self.write_jb_env(payload_mode="router_dir", delay_ms=20000)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def write_jb_env(
        self,
        payload_mode: str = "router_dir",
        delay_ms: int = 20000,
        jb_mode: str = "auto",
        auto_zh_hans: str = "0",
        auto_ftpsrv: str = "0",
    ) -> None:
        content = (
            f"JB_ROOT='{self.jb_root}'\n"
            f"JB_MODE='{jb_mode}'\n"
            f"JB_LAN_IP='192.168.3.1'\n"
            f"JB_HTTP_PORT='18080'\n"
            f"JB_HTTPS_PORT='18443'\n"
            f"JB_PAYLOAD_MODE='{payload_mode}'\n"
            f"JB_PAYLOAD_DIR='{self.payload_dir}'\n"
            f"JB_PAYLOAD_DELAY_MS='{delay_ms}'\n"
            f"JB_SERVED_DIR='{self.served_dir}'\n"
            f"JB_AUTO_ZH_HANS='{auto_zh_hans}'\n"
            f"JB_AUTO_FTPSRV='{auto_ftpsrv}'\n"
        )
        self.env_file.write_text(content, encoding="utf-8")

    def invoke_cgi(
        self,
        method: str,
        uri: str,
        extra_env: dict[str, str] | None = None,
    ) -> tuple[str, dict[str, str], bytes]:
        env = os.environ.copy()
        env["PS5BLOCK_JB_ENV_FILE"] = str(self.env_file)
        env["REQUEST_METHOD"] = method
        env["REQUEST_URI"] = uri
        if extra_env:
            env.update(extra_env)
        proc = subprocess.run(
            ["/bin/sh", str(JB_HTTP_SCRIPT)],
            env=env,
            capture_output=True,
            check=True,
        )
        return parse_cgi_response(proc.stdout)

    def test_empty_list_and_exact_content_length(self) -> None:
        status, headers, body = self.invoke_cgi("GET", "/payloads/list")
        self.assertEqual(status, "200 OK")
        self.assertEqual(headers.get("content-type"), "application/json; charset=utf-8")
        self.assertEqual(int(headers["content-length"]), len(body))
        self.assertNotIn("content-encoding", headers)

        manifest = json.loads(body.decode("utf-8"))
        self.assertEqual(manifest["mode"], "router_dir")
        self.assertEqual(manifest["dir"], str(self.payload_dir))
        self.assertEqual(manifest["delay_ms"], 20000)
        self.assertEqual(manifest["inject_url"], "/inject.html#auto")
        self.assertEqual(manifest["payloads"], [])

    def test_natural_sort_and_file_filtering(self) -> None:
        (self.payload_dir / "10-kstuff.elf").write_bytes(b"\x7fELF10")
        (self.payload_dir / "2-first.bin").write_bytes(b"BIN2")
        (self.payload_dir / "20-ps5upload.ELF").write_bytes(b"\x7fELF20")
        (self.payload_dir / "100-last.BIN").write_bytes(b"BIN100")
        # Non-payload or invalid names that must be ignored
        (self.payload_dir / ".hidden.elf").write_bytes(b"hide")
        (self.payload_dir / "README.md").write_text("docs", encoding="utf-8")
        (self.payload_dir / "10-kstuff.elf.sha256").write_text("abc", encoding="utf-8")
        (self.payload_dir / "bad name.elf").write_bytes(b"space")
        (self.payload_dir / "subdir.elf").mkdir()

        status, _, body = self.invoke_cgi("GET", "/payloads/list")
        self.assertEqual(status, "200 OK")
        manifest = json.loads(body.decode("utf-8"))
        names = [entry["name"] for entry in manifest["payloads"]]
        self.assertEqual(names, ["2-first.bin", "10-kstuff.elf", "20-ps5upload.ELF", "100-last.BIN"])

        # Live reload without restarting anything
        (self.payload_dir / "1-boot.elf").write_bytes(b"\x7fELF1")
        (self.payload_dir / "20-ps5upload.ELF").unlink()
        _, _, body2 = self.invoke_cgi("GET", "/payloads/list")
        names2 = [entry["name"] for entry in json.loads(body2.decode("utf-8"))["payloads"]]
        self.assertEqual(names2, ["1-boot.elf", "2-first.bin", "10-kstuff.elf", "100-last.BIN"])

    def test_binary_download_headers_and_served_receipt(self) -> None:
        elf_bytes = b"\x7fELF\x02\x01\x01\x00" + bytes(range(256)) + b"\x00\xfftail"
        (self.payload_dir / "10-kstuff.elf").write_bytes(elf_bytes)

        # HEAD must return exact elfldr headers without bumping served count
        st_head, hdr_head, body_head = self.invoke_cgi("HEAD", "/payloads/10-kstuff.elf")
        self.assertEqual(st_head, "200 OK")
        self.assertEqual(hdr_head.get("content-type"), "application/octet-stream")
        self.assertEqual(int(hdr_head["content-length"]), len(elf_bytes))
        self.assertNotIn("content-encoding", hdr_head)
        self.assertEqual(body_head, b"")

        _, _, list_after_head = self.invoke_cgi("GET", "/payloads/list")
        self.assertEqual(json.loads(list_after_head)["payloads"][0]["served"], 0)

        # GET must return exact binary bytes and increment served counter
        st_get, hdr_get, body_get = self.invoke_cgi("GET", "/payloads/10-kstuff.elf")
        self.assertEqual(st_get, "200 OK")
        self.assertEqual(hdr_get.get("content-type"), "application/octet-stream")
        self.assertEqual(int(hdr_get["content-length"]), len(elf_bytes))
        self.assertNotIn("content-encoding", hdr_get)
        self.assertEqual(body_get, elf_bytes)

        _, _, list_after_get1 = self.invoke_cgi("GET", "/payloads/list")
        entry1 = json.loads(list_after_get1)["payloads"][0]
        self.assertEqual(entry1["served"], 1)
        self.assertGreater(entry1["last_served"], 0)

        # Percent-encoded valid filename also works and bumps served to 2
        st_enc, _, body_enc = self.invoke_cgi("GET", "/payloads/10-kstuff%2eelf")
        self.assertEqual(st_enc, "200 OK")
        self.assertEqual(body_enc, elf_bytes)

        _, _, list_after_get2 = self.invoke_cgi("GET", "/payloads/list")
        self.assertEqual(json.loads(list_after_get2)["payloads"][0]["served"], 2)

    def test_security_rejections_and_symlink_escape(self) -> None:
        (self.payload_dir / "10-kstuff.elf").write_bytes(b"ok")
        outside_secret = self.base / "secret.elf"
        outside_secret.write_bytes(b"SECRET")
        (self.payload_dir / "escape.elf").symlink_to(outside_secret)

        bad_paths = [
            "/payloads/../secret.elf",
            "/payloads/..%2fsecret.elf",
            "/payloads/%2e%2e%2fsecret.elf",
            "/payloads/.hidden.elf",
            "/payloads/10-kstuff.elf%00.bin",
            "/payloads/bad%20name.elf",
            "/payloads/README.md",
            "/payloads/escape.elf",
            "/payloads/missing.elf",
        ]
        for uri in bad_paths:
            status, _, _ = self.invoke_cgi("GET", uri)
            self.assertEqual(status, "404 Not Found", f"Expected 404 for {uri}, got {status}")

        for method, uri in [("POST", "/payloads/list"), ("DELETE", "/payloads/10-kstuff.elf")]:
            status, headers, _ = self.invoke_cgi(method, uri)
            self.assertEqual(status, "405 Method Not Allowed")
            self.assertEqual(headers.get("allow"), "GET, HEAD")

    def test_inject_redirect_and_pldmgr_mode(self) -> None:
        st1, hdr1, _ = self.invoke_cgi("GET", "/inject")
        self.assertEqual(st1, "302 Found")
        self.assertEqual(hdr1.get("location"), "/inject.html")

        st2, hdr2, _ = self.invoke_cgi("GET", "/inject?lang=en")
        self.assertEqual(st2, "302 Found")
        self.assertEqual(hdr2.get("location"), "/inject.html?lang=en")

        self.write_jb_env(payload_mode="pldmgr", delay_ms=15000)
        st3, _, body3 = self.invoke_cgi("GET", "/payloads/list")
        self.assertEqual(st3, "200 OK")
        manifest = json.loads(body3.decode("utf-8"))
        self.assertEqual(manifest["mode"], "pldmgr")
        self.assertEqual(manifest["delay_ms"], 15000)

    def test_pldmgr_post_jb_opt_in_and_cooldown(self) -> None:
        # Off by default: neither /pldmgr/ensure-zh nor /pldmgr/post-jb may queue
        for endpoint in ("/pldmgr/ensure-zh?wait=1", "/pldmgr/post-jb?wait=1"):
            st_off, _, body_off = self.invoke_cgi("GET", endpoint, {"REMOTE_ADDR": "192.168.3.210"})
            self.assertEqual(st_off, "200 OK")
            self.assertEqual(
                json.loads(body_off),
                {"enabled": False, "queued": False, "auto_zh_hans": False, "auto_ftpsrv": False},
            )

        # Enabled (FTP only or both): queues once with mock ps5block and respects 20s cooldown
        self.write_jb_env(payload_mode="pldmgr", auto_zh_hans="0", auto_ftpsrv="1")
        call_log = self.base / "post-jb-auto.log"
        fake_bin = self.base / "fake-ps5block"
        fake_bin.write_text(
            f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> '{call_log}'\n",
            encoding="utf-8",
        )
        fake_bin.chmod(fake_bin.stat().st_mode | stat.S_IXUSR)

        st_on, _, body_on = self.invoke_cgi(
            "GET",
            "/pldmgr/post-jb?wait=1",
            {"REMOTE_ADDR": "192.168.3.210", "PS5BLOCK_BIN": str(fake_bin)},
        )
        self.assertEqual(st_on, "200 OK")
        parsed_on = json.loads(body_on)
        self.assertTrue(parsed_on["enabled"])
        self.assertTrue(parsed_on["queued"])
        self.assertFalse(parsed_on["auto_zh_hans"])
        self.assertTrue(parsed_on["auto_ftpsrv"])
        self.assertEqual(parsed_on["wait_sec"], 25)

        st_dup, _, body_dup = self.invoke_cgi(
            "GET",
            "/pldmgr/ensure-zh?wait=1",
            {"REMOTE_ADDR": "192.168.3.210", "PS5BLOCK_BIN": str(fake_bin)},
        )
        self.assertEqual(st_dup, "200 OK")
        self.assertEqual(json.loads(body_dup).get("reason"), "cooldown")


class TestPs5blockCliPayloadManagement(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory(prefix="ps5jb-cli-test-")
        self.base = Path(self.tmpdir.name)
        self.mock_bin = self.base / "bin"
        self.state_dir = self.base / "state"
        self.upload_dir = self.base / "upload"
        self.payload_dir = self.base / "router-payloads"
        self.uci_store = self.base / "uci.kv"

        self.mock_bin.mkdir()
        self.state_dir.mkdir()
        self.upload_dir.mkdir()
        self.payload_dir.mkdir()

        self.write_uci_kv({
            "ps5block.main.jb_payload_mode": "router_dir",
            "ps5block.main.jb_payload_dir": str(self.payload_dir),
            "ps5block.main.jb_payload_delay_ms": "20000",
            "ps5block.main.payload_port": "9021",
        })

        mock_uci = self.mock_bin / "uci"
        mock_uci.write_text(
            "#!/bin/sh\n"
            f"STORE='{self.uci_store}'\n"
            'if [ "$1" = "-q" ]; then shift; fi\n'
            'if [ "$1" = "get" ]; then\n'
            '  awk -F= -v k="$2" \'$1 == k { sub(/^[^=]*=/, ""); print; found=1; exit } END { exit !found }\' "$STORE"\n'
            "  exit $?\n"
            "fi\n"
            "exit 0\n",
            encoding="utf-8",
        )
        mock_uci.chmod(mock_uci.stat().st_mode | stat.S_IXUSR)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def write_uci_kv(self, kv: dict[str, str]) -> None:
        lines = [f"{k}={v}\n" for k, v in kv.items()]
        self.uci_store.write_text("".join(lines), encoding="utf-8")

    def run_cli(self, *args: str, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
        env = os.environ.copy()
        env["PATH"] = f"{self.mock_bin}:{env['PATH']}"
        env["PS5BLOCK_STATE_DIR"] = str(self.state_dir)
        env["PS5BLOCK_PAYLOAD_DIR"] = str(self.upload_dir)
        env["QUIET"] = "1"
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            ["/bin/sh", str(PS5BLOCK_SCRIPT), *args],
            env=env,
            capture_output=True,
            text=True,
        )

    def test_version_and_save_send_delete_lifecycle(self) -> None:
        ver_proc = self.run_cli("version")
        self.assertEqual(ver_proc.returncode, 0)
        self.assertEqual(ver_proc.stdout.strip(), "2.3.0")

        # Save uploaded binary into router library
        sample_elf = b"\x7fELF-router-payload-sample"
        staged = self.upload_dir / "upload.bin"
        staged.write_bytes(sample_elf)
        save_proc = self.run_cli("jb-payload-save", "10-kstuff.elf")
        self.assertEqual(save_proc.returncode, 0, save_proc.stderr)
        self.assertFalse(staged.exists(), "Staged upload.bin should be cleaned up")
        stored = self.payload_dir / "10-kstuff.elf"
        self.assertTrue(stored.is_file())
        self.assertEqual(stored.read_bytes(), sample_elf)

        # Invalid filename must fail and clean up upload.bin
        staged.write_bytes(b"bad")
        bad_save = self.run_cli("jb-payload-save", "../evil.elf")
        self.assertNotEqual(bad_save.returncode, 0)
        self.assertFalse(staged.exists())

        # Send from router library via mock nc (verifies target validation, port check, bytes sent, and file preservation)
        nc_log = self.base / "nc-calls.log"
        nc_payload_out = self.base / "nc-sent.bin"
        mock_nc = self.mock_bin / "nc"
        mock_nc.write_text(
            "#!/bin/sh\n"
            f"LOG='{nc_log}'\n"
            f"OUT='{nc_payload_out}'\n"
            'printf "%s:%s\\n" "$1" "$2" >> "$LOG"\n'
            'if [ "${MOCK_NC_CLOSED:-0}" = "1" ]; then exit 1; fi\n'
            'cat > "$OUT"\n'
            "exit 0\n",
            encoding="utf-8",
        )
        mock_nc.chmod(mock_nc.stat().st_mode | stat.S_IXUSR)

        # Closed port returns rc=4 and preserves router library file
        closed_proc = self.run_cli(
            "jb-payload-send", "192.168.3.110", "10-kstuff.elf", extra_env={"MOCK_NC_CLOSED": "1"}
        )
        self.assertEqual(closed_proc.returncode, 4, closed_proc.stderr)
        self.assertTrue(stored.is_file(), "jb-payload-send must keep file even when port is closed")

        # Open port streams exact payload bytes and preserves router library file
        nc_log.unlink()
        send_proc = self.run_cli("jb-payload-send", "192.168.3.110", "10-kstuff.elf")
        self.assertEqual(send_proc.returncode, 0, send_proc.stderr)
        self.assertEqual(nc_log.read_text(encoding="utf-8").splitlines(), ["192.168.3.110:9021", "192.168.3.110:9021"])
        self.assertEqual(nc_payload_out.read_bytes(), sample_elf)
        self.assertTrue(stored.is_file(), "jb-payload-send must keep the stored file in router library")

        # Delete removes file and served state
        served_state = self.state_dir / "served/10-kstuff.elf.state"
        served_state.parent.mkdir(parents=True, exist_ok=True)
        served_state.write_text("2 1700000000\n", encoding="utf-8")
        del_proc = self.run_cli("jb-payload-delete", "10-kstuff.elf")
        self.assertEqual(del_proc.returncode, 0, del_proc.stderr)
        self.assertFalse(stored.exists())
        self.assertFalse(served_state.exists())

    def test_pldmgr_ensure_zh_via_curl_and_nc_fallback(self) -> None:
        import socket

        # Loopback targets must always be rejected by valid_ip4_single
        loopback_res = self.run_cli("pldmgr-ensure-zh", "127.0.0.1", "auto")
        self.assertEqual(loopback_res.returncode, 3)
        self.assertEqual(json.loads(loopback_res.stdout)["status"], "no_ip")

        # Discover a bindable non-loopback IPv4 on this host so both curl and nc hit a real HTTPServer
        probe_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe_sock.connect(("192.0.2.1", 80))
            bind_ip = probe_sock.getsockname()[0]
        finally:
            probe_sock.close()
        self.assertFalse(bind_ip.startswith("127."), f"Expected non-loopback IPv4, got {bind_ip}")

        sample_zh = b"\x7fELF-syslang-zh-Hans-v0.3b-test"
        zh_file = self.base / "syslang-zh-Hans-v0.3b.elf"
        zh_file.write_bytes(sample_zh)

        for force_nc in ("0", "1"):
            state: dict[str, object] = {
                "items": [],
                "config": {"AUTOLOAD_ENABLED": False, "AUTOLOAD_LIST": "local/ftpsrv"},
                "uploaded_bytes": b"",
                "launched": [],
            }

            class MockPldmgrHandler(BaseHTTPRequestHandler):
                protocol_version = "HTTP/1.1"

                def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                    return

                def do_GET(self) -> None:
                    if self.headers.get("X-PLDMGR-Request") != "1":
                        self.send_response(403)
                        self.send_header("Connection", "close")
                        self.end_headers()
                        return
                    if self.path == "/list_payloads":
                        payload = json.dumps({"items": state["items"]}, indent=2).encode("utf-8")
                    elif self.path == "/get_config":
                        payload = json.dumps(state["config"]).encode("utf-8")
                    else:
                        self.send_response(404)
                        self.send_header("Connection", "close")
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(payload)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(payload)

                def do_POST(self) -> None:
                    if self.headers.get("X-PLDMGR-Request") != "1":
                        self.send_response(403)
                        self.send_header("Connection", "close")
                        self.end_headers()
                        return
                    length = int(self.headers.get("Content-Length") or "0")
                    body = self.rfile.read(length) if length > 0 else b""
                    if self.path.startswith("/manage:upload?"):
                        state["uploaded_bytes"] = body
                        state["items"] = [
                            {
                                "slot": "local/syslang-zh-hans",
                                "path": "/data/pldmgr/payloads/local/syslang-zh-hans/syslang-zh-Hans-v0.3b.elf",
                            }
                        ]
                        reply = b"OK"
                    elif self.path == "/set_config":
                        state["config"] = json.loads(body.decode("utf-8"))
                        reply = b"OK"
                    elif self.path.startswith("/loadpayload:"):
                        cast_launched = state["launched"]
                        assert isinstance(cast_launched, list)
                        cast_launched.append(self.path.split(":", 1)[1])
                        reply = b"OK"
                    else:
                        self.send_response(404)
                        self.send_header("Connection", "close")
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(reply)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(reply)

            server = HTTPServer((bind_ip, 0), MockPldmgrHandler)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                extra = {
                    "PS5BLOCK_PLDMGR_PORT": str(port),
                    "PS5BLOCK_ZH_ELF": str(zh_file),
                    "PS5BLOCK_FORCE_NC_HTTP": force_nc,
                }
                # First run (auto): installs, preserves local/ftpsrv + appends local/syslang-zh-hans, launches once
                first = self.run_cli("pldmgr-ensure-zh", bind_ip, "auto", extra_env=extra)
                self.assertEqual(first.returncode, 0, f"force_nc={force_nc}: {first.stdout} {first.stderr}")
                r1 = json.loads(first.stdout)
                self.assertEqual(r1["status"], "installed")
                self.assertTrue(r1["installed"])
                self.assertTrue(r1["autoload_added"])
                self.assertTrue(r1["launched"])
                self.assertEqual(state["uploaded_bytes"], sample_zh)
                self.assertEqual(
                    state["config"],
                    {"AUTOLOAD_ENABLED": True, "AUTOLOAD_LIST": "local/ftpsrv,local/syslang-zh-hans"},
                )
                self.assertEqual(len(state["launched"]), 1)

                # Second run (auto): idempotent no-op, must NOT double-launch
                second = self.run_cli("pldmgr-ensure-zh", bind_ip, "auto", extra_env=extra)
                self.assertEqual(second.returncode, 0, second.stdout)
                r2 = json.loads(second.stdout)
                self.assertEqual(r2["status"], "already_ready")
                self.assertFalse(r2["installed"])
                self.assertFalse(r2["autoload_added"])
                self.assertFalse(r2["launched"])
                self.assertEqual(len(state["launched"]), 1)

                # Explicit apply: launches again on demand
                third = self.run_cli("pldmgr-ensure-zh", bind_ip, "apply", extra_env=extra)
                self.assertEqual(third.returncode, 0, third.stdout)
                r3 = json.loads(third.stdout)
                self.assertEqual(r3["status"], "already_ready")
                self.assertTrue(r3["launched"])
                self.assertEqual(len(state["launched"]), 2)
            finally:
                server.shutdown()
                server.server_close()

    def test_pldmgr_ensure_ftp_and_extra_send(self) -> None:
        import socket

        probe_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe_sock.connect(("192.0.2.1", 80))
            bind_ip = probe_sock.getsockname()[0]
        finally:
            probe_sock.close()

        sample_ftp = b"\x7fELF-ftpsrv-v0.23-test"
        ftp_file = self.base / "ftpsrv-ps5.elf"
        ftp_file.write_bytes(sample_ftp)

        state: dict[str, object] = {
            "items": [],
            "config": {"AUTOLOAD_ENABLED": True, "AUTOLOAD_LIST": "local/kstuff"},
            "uploaded_bytes": b"",
            "launched": [],
        }

        class MockFtpPldmgrHandler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                return

            def do_GET(self) -> None:
                if self.headers.get("X-PLDMGR-Request") != "1":
                    self.send_response(403)
                    self.send_header("Connection", "close")
                    self.end_headers()
                    return
                if self.path == "/list_payloads":
                    payload = json.dumps({"items": state["items"]}, indent=2).encode("utf-8")
                elif self.path == "/get_config":
                    payload = json.dumps(state["config"]).encode("utf-8")
                else:
                    self.send_response(404)
                    self.send_header("Connection", "close")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(payload)

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length") or "0")
                body = self.rfile.read(length) if length > 0 else b""
                if self.path.startswith("/manage:upload?"):
                    state["uploaded_bytes"] = body
                    state["items"] = [
                        {
                            "slot": "local/ftpsrv",
                            "path": "/data/pldmgr/payloads/local/ftpsrv/ftpsrv-ps5.elf",
                        }
                    ]
                    reply = b"OK"
                elif self.path == "/set_config":
                    state["config"] = json.loads(body.decode("utf-8"))
                    reply = b"OK"
                elif self.path.startswith("/loadpayload:"):
                    cast_launched = state["launched"]
                    assert isinstance(cast_launched, list)
                    cast_launched.append(self.path.split(":", 1)[1])
                    reply = b"OK"
                else:
                    self.send_response(404)
                    self.send_header("Connection", "close")
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(reply)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(reply)

        server = HTTPServer((bind_ip, 0), MockFtpPldmgrHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            extra = {
                "PS5BLOCK_PLDMGR_PORT": str(port),
                "PS5BLOCK_FTP_ELF": str(ftp_file),
            }
            res = self.run_cli("pldmgr-ensure-ftp", bind_ip, "auto", extra_env=extra)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            parsed = json.loads(res.stdout)
            self.assertEqual(parsed["status"], "installed")
            self.assertTrue(parsed["installed"])
            self.assertTrue(parsed["autoload_added"])
            self.assertTrue(parsed["launched"])
            self.assertEqual(state["uploaded_bytes"], sample_ftp)
            self.assertEqual(
                state["config"],
                {"AUTOLOAD_ENABLED": True, "AUTOLOAD_LIST": "local/kstuff,local/ftpsrv"},
            )
        finally:
            server.shutdown()
            server.server_close()

        # Test extra-send with mock nc
        nc_sent = self.base / "extra-sent.bin"
        mock_nc = self.mock_bin / "nc"
        mock_nc.write_text(
            "#!/bin/sh\n"
            f"OUT='{nc_sent}'\n"
            'if [ "${MOCK_NC_CLOSED:-0}" = "1" ]; then exit 1; fi\n'
            'cat > "$OUT"\n'
            "exit 0\n",
            encoding="utf-8",
        )
        mock_nc.chmod(mock_nc.stat().st_mode | stat.S_IXUSR)

        sample_rp = b"\x7fELF-rp-fg-activate-v4-test"
        rp_file = self.base / "rp_fg_activate_v4.elf"
        rp_file.write_bytes(sample_rp)

        bad_key = self.run_cli("extra-send", "192.168.3.111", "unknown_key")
        self.assertEqual(bad_key.returncode, 2)
        self.assertEqual(json.loads(bad_key.stdout)["status"], "bad_extra")

        closed_extra = self.run_cli(
            "extra-send",
            "192.168.3.111",
            "rp_activate",
            extra_env={"PS5BLOCK_RP_ACTIVATE_ELF": str(rp_file), "MOCK_NC_CLOSED": "1"},
        )
        self.assertEqual(closed_extra.returncode, 4)
        self.assertEqual(json.loads(closed_extra.stdout)["status"], "closed")

        sent_extra = self.run_cli(
            "extra-send",
            "192.168.3.111",
            "rp_activate",
            extra_env={"PS5BLOCK_RP_ACTIVATE_ELF": str(rp_file)},
        )
        self.assertEqual(sent_extra.returncode, 0, sent_extra.stdout + sent_extra.stderr)
        sent_parsed = json.loads(sent_extra.stdout)
        self.assertEqual(sent_parsed["status"], "sent")
        self.assertEqual(sent_parsed["extra"], "rp_activate")
        self.assertEqual(sent_parsed["size"], len(sample_rp))
        self.assertEqual(nc_sent.read_bytes(), sample_rp)

    def test_sony_oui_registry_includes_latest_ps5_slim_prefixes(self) -> None:
        oui_lines = [
            line.strip().lower()
            for line in (REPO_ROOT / "src/usr/share/ps5block/oui.txt").read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
        self.assertGreaterEqual(len(oui_lines), 45)
        for prefix in ("54:e6:fd", "b4:1f:4d", "c0:15:1b", "98:fa:2e"):
            self.assertIn(prefix, oui_lines)

    def test_dual_tier_packaging_and_sanitized_extras(self) -> None:
        extras_dir = REPO_ROOT / "jb-host/www/extras"
        expected_extras = (
            "syslang-zh-Hans-v0.3b.elf",
            "ftpsrv-ps5.elf",
            "rp_fg_activate_v4.elf",
            "rp_pin_notify.elf",
            "eymenhuda-elninoautoloader.elf",
        )
        for fname in expected_extras:
            blob = (extras_dir / fname).read_bytes()
            self.assertTrue(blob.startswith(b"\x7fELF"), f"{fname} missing ELF header")

        # Verify public extras-src/ contains zero personal usernames or private LAN IPs
        for src_file in (REPO_ROOT / "extras-src").rglob("*"):
            if not src_file.is_file():
                continue
            txt = src_file.read_text(encoding="utf-8", errors="ignore").lower()
            for forbidden_tok in ("xiaomu", "192.168.3.", "jkingw"):
                self.assertNotIn(forbidden_tok, txt, f"Sanitization leak {forbidden_tok!r} in {src_file}")

        # Build standard + blob-free core .ipk into temp directory and inspect contents
        out_dir = self.base / "dual-dist"
        subprocess.run(
            ["python3", str(REPO_ROOT / "tools/build_release.py"), "--skip-apk", "--out-dir", str(out_dir)],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        std_ipk = next(out_dir.glob("luci-app-ps5block_*.ipk"))
        core_ipk = next(out_dir.glob("luci-app-ps5block-core_*.ipk"))

        def read_ipk(pkg: Path) -> tuple[str, set[str]]:
            with tarfile.open(pkg, "r:gz") as outer:
                ctrl_tar = outer.extractfile("./control.tar.gz")
                assert ctrl_tar is not None
                with tarfile.open(fileobj=ctrl_tar, mode="r:gz") as ctf:
                    ctrl_file = ctf.extractfile("./control")
                    assert ctrl_file is not None
                    ctrl_text = ctrl_file.read().decode("utf-8")
                data_tar = outer.extractfile("./data.tar.gz")
                assert data_tar is not None
                with tarfile.open(fileobj=data_tar, mode="r:gz") as dtf:
                    return ctrl_text, set(dtf.getnames())

        std_ctrl, std_files = read_ipk(std_ipk)
        core_ctrl, core_files = read_ipk(core_ipk)

        self.assertIn("Conflicts: luci-app-ps5block-core", std_ctrl)
        self.assertIn("Conflicts: luci-app-ps5block", core_ctrl)
        self.assertIn("Provides: luci-app-ps5block", core_ctrl)
        for fname in expected_extras:
            self.assertIn(f"./usr/share/ps5block/jb-host/www/extras/{fname}", std_files)
        self.assertEqual(
            [f for f in core_files if f.lower().endswith((".elf", ".bin")) or "/jb-host/" in f],
            [],
        )


class TestFrontendAndUiContracts(unittest.TestCase):
    def test_zero_css_gradients(self) -> None:
        for path in (LUCI_MAIN_JS, INDEX_HTML, INJECT_HTML):
            content = path.read_text(encoding="utf-8")
            self.assertNotIn("gradient", content.lower(), f"Forbidden CSS gradient in {path}")

    def test_js_syntax_and_inline_scripts(self) -> None:
        for js_file in (LUCI_MAIN_JS, ELNINO_JS, RELAPSE_JS):
            subprocess.run(["node", "--check", str(js_file)], check=True)

        for html_file in (INDEX_HTML, INJECT_HTML):
            html = html_file.read_text(encoding="utf-8")
            scripts = re.findall(r"<script[^>]*>(.*?)</script>", html, re.S)
            self.assertGreater(len(scripts), 0, f"No inline <script> found in {html_file}")
            for script_body in scripts:
                with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
                    tf.write(script_body)
                    temp_js = tf.name
                try:
                    subprocess.run(["node", "--check", temp_js], check=True)
                finally:
                    os.unlink(temp_js)

    def test_exploit_hooks_support_router_dir_and_fallback(self) -> None:
        elnino_src = ELNINO_JS.read_text(encoding="utf-8")
        relapse_src = RELAPSE_JS.read_text(encoding="utf-8")
        for label, src in (("elnino", elnino_src), ("relapse", relapse_src)):
            self.assertIn("/payloads/list", src, f"{label} must query /payloads/list")
            self.assertIn("router_dir", src, f"{label} must handle router_dir mode")
            self.assertIn("/inject.html#auto", src, f"{label} must navigate to /inject.html#auto")
        self.assertIn("autoload.elf", elnino_src)
        self.assertIn("pldmgr.elf", relapse_src)


if __name__ == "__main__":
    unittest.main()
