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
import shutil
import stat
import subprocess
import tarfile
import tempfile
import threading
import time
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
            'if [ "$1" = "show" ]; then\n'
            '  if [ -n "$2" ]; then\n'
            '    awk -v p="$2." \'index($0, p) == 1 { print }\' "$STORE"\n'
            "  else\n"
            '    cat "$STORE"\n'
            "  fi\n"
            "  exit 0\n"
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
        mock_cron_init = self.mock_bin / "init-cron"
        if not mock_cron_init.exists():
            mock_cron_init.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            mock_cron_init.chmod(mock_cron_init.stat().st_mode | stat.S_IXUSR)
        mock_dnsmasq_init = self.mock_bin / "init-dnsmasq"
        if not mock_dnsmasq_init.exists():
            mock_dnsmasq_init.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            mock_dnsmasq_init.chmod(mock_dnsmasq_init.stat().st_mode | stat.S_IXUSR)

        env = os.environ.copy()
        env["PATH"] = f"{self.mock_bin}:{env['PATH']}"
        env["PS5BLOCK_STATE_DIR"] = str(self.state_dir)
        env["PS5BLOCK_PAYLOAD_DIR"] = str(self.upload_dir)
        env["PS5BLOCK_CRON_FILE"] = str(self.base / "crontabs" / "root")
        env["PS5BLOCK_CRON_INIT"] = str(mock_cron_init)
        env["PS5BLOCK_DNSMASQ_INIT"] = str(mock_dnsmasq_init)
        env["PS5BLOCK_DNS_STATE"] = str(self.base / "ps5block.dns")
        env["PS5BLOCK_FW4_PERSIST"] = str(self.base / "ruleset-post" / "98-ps5block.nft")
        env["PS5BLOCK_ECM_DEFUNCT"] = str(self.base / "no-ecm-defunct")
        env["PS5BLOCK_OPENWRT_RELEASE"] = str(self.base / "no-openwrt-release")
        env["PS5BLOCK_NO_SYSLOG"] = "1"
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
        self.assertEqual(ver_proc.stdout.strip(), "2.4.0")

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

        self.assertIn("Depends: libc, luci-base, firewall4, uhttpd", std_ctrl)
        self.assertNotIn("openssl-util", std_ctrl)
        self.assertIn("Conflicts: luci-app-ps5block-core", std_ctrl)
        self.assertIn("Conflicts: luci-app-ps5block", core_ctrl)
        self.assertIn("Provides: luci-app-ps5block", core_ctrl)
        for fname in expected_extras:
            self.assertIn(f"./usr/share/ps5block/jb-host/www/extras/{fname}", std_files)
        self.assertEqual(
            [f for f in core_files if f.lower().endswith((".elf", ".bin")) or "/jb-host/" in f],
            [],
        )

    def test_makefile_disables_rstrip_after_package_mk(self) -> None:
        mk_text = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
        inc_match = re.search(r"^include\s+\$\(INCLUDE_DIR\)/package\.mk\b", mk_text, re.M)
        rstrip_match = re.search(r"^RSTRIP:=:\s*$", mk_text, re.M)
        strip_match = re.search(r"^STRIP:=:\s*$", mk_text, re.M)
        self.assertIsNotNone(inc_match, "Makefile missing include $(INCLUDE_DIR)/package.mk")
        self.assertIsNotNone(rstrip_match, "Makefile must define RSTRIP:=: to preserve PS5 ELF payloads")
        self.assertIsNotNone(strip_match, "Makefile must define STRIP:=: to preserve PS5 ELF payloads")
        assert inc_match is not None and rstrip_match is not None and strip_match is not None
        self.assertGreater(
            rstrip_match.start(),
            inc_match.end(),
            "RSTRIP:=: must appear after include $(INCLUDE_DIR)/package.mk or OpenWrt buildroot overwrites it",
        )
        self.assertGreater(
            strip_match.start(),
            inc_match.end(),
            "STRIP:=: must appear after include $(INCLUDE_DIR)/package.mk",
        )

    def test_console_live_probe_states_and_busybox_compat(self) -> None:
        import shutil
        import socket
        import time

        # Loopback target must always be rejected
        loop_proc = self.run_cli("probe", "127.0.0.1")
        self.assertEqual(loop_proc.returncode, 3)
        self.assertEqual(json.loads(loop_proc.stdout)["status"], "no_ip")

        # Discover a bindable non-loopback LAN IPv4
        probe_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe_sock.connect(("192.0.2.1", 80))
            bind_ip = probe_sock.getsockname()[0]
        finally:
            probe_sock.close()
        self.assertFalse(bind_ip.startswith("127."))

        def free_port() -> int:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.bind((bind_ip, 0))
            p = s.getsockname()[1]
            s.close()
            return p

        # Start mock Payload Manager HTTP server (:8084)
        class MockPmStatusHandler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: object) -> None:  # noqa: A002
                return

            def do_GET(self) -> None:
                if self.path == "/get_config" and self.headers.get("X-PLDMGR-Request") == "1":
                    body = b'{"AUTOLOAD_ENABLED":true,"AUTOLOAD_LIST":""}'
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(403)
                    self.send_header("Connection", "close")
                    self.end_headers()

        pm_server = HTTPServer((bind_ip, 0), MockPmStatusHandler)
        pm_port = pm_server.server_address[1]
        threading.Thread(target=pm_server.serve_forever, daemon=True).start()

        # Start mock elfldr TCP server (closes on 0-byte EOF, matching john-tornblom/elfldr)
        elf_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        elf_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        elf_sock.bind((bind_ip, 0))
        elf_sock.listen(8)
        elf_port = elf_sock.getsockname()[1]

        def serve_elf() -> None:
            while True:
                try:
                    conn, _ = elf_sock.accept()
                    conn.settimeout(0.5)
                    try:
                        conn.recv(64)
                    except OSError:
                        pass
                    conn.close()
                except OSError:
                    break

        threading.Thread(target=serve_elf, daemon=True).start()

        # Start mock ftpsrv TCP server (sends 220 banner, exits cleanly on QUIT)
        ftp_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        ftp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        ftp_sock.bind((bind_ip, 0))
        ftp_sock.listen(8)
        ftp_port = ftp_sock.getsockname()[1]

        def serve_ftp() -> None:
            while True:
                try:
                    conn, _ = ftp_sock.accept()
                    conn.settimeout(0.5)
                    try:
                        conn.sendall(b"220 PS5 FTP Ready\r\n")
                        conn.recv(64)
                        conn.sendall(b"221 Goodbye\r\n")
                    except OSError:
                        pass
                    conn.close()
                except OSError:
                    break

        threading.Thread(target=serve_ftp, daemon=True).start()

        closed_pm = free_port()
        closed_elf = free_port()
        closed_ftp = free_port()

        try:
            self.write_uci_kv({
                "ps5block.main.payload_port": str(elf_port),
            })

            # 1. Full jailbroken (curl + OpenBSD nc, and nc-only HTTP fallback)
            for force_nc in ("0", "1"):
                full = self.run_cli(
                    "probe",
                    bind_ip,
                    extra_env={
                        "PS5BLOCK_PLDMGR_PORT": str(pm_port),
                        "PS5BLOCK_FTP_PORT": str(ftp_port),
                        "PS5BLOCK_FORCE_NC_HTTP": force_nc,
                    },
                )
                self.assertEqual(full.returncode, 0, full.stdout + full.stderr)
                parsed = json.loads(full.stdout)
                self.assertGreater(parsed["probed_at"], 0)
                self.assertEqual(len(parsed["consoles"]), 1)
                c = parsed["consoles"][0]
                self.assertEqual(c["ip"], bind_ip)
                self.assertEqual(c["jb_state"], "jailbroken", f"force_nc={force_nc}: {c}")
                self.assertTrue(c["online"])
                self.assertTrue(c["reachable"])
                self.assertTrue(c["pldmgr_open"])
                self.assertTrue(c["elfldr_open"])
                self.assertTrue(c["ftp_open"])

            # 2. Partial jailbroken (elfldr open, pldmgr & ftp closed)
            partial = self.run_cli(
                "probe",
                bind_ip,
                extra_env={
                    "PS5BLOCK_PLDMGR_PORT": str(closed_pm),
                    "PS5BLOCK_FTP_PORT": str(closed_ftp),
                },
            )
            self.assertEqual(partial.returncode, 0, partial.stderr)
            c_part = json.loads(partial.stdout)["consoles"][0]
            self.assertEqual(c_part["jb_state"], "jailbroken")
            self.assertFalse(c_part["pldmgr_open"])
            self.assertTrue(c_part["elfldr_open"])
            self.assertFalse(c_part["ftp_open"])

            # 3. Online but not jailbroken (ping succeeds, all 3 ports closed)
            self.write_uci_kv({"ps5block.main.payload_port": str(closed_elf)})
            not_jb = self.run_cli(
                "probe",
                bind_ip,
                extra_env={
                    "PS5BLOCK_PLDMGR_PORT": str(closed_pm),
                    "PS5BLOCK_FTP_PORT": str(closed_ftp),
                },
            )
            self.assertEqual(not_jb.returncode, 0, not_jb.stderr)
            c_notjb = json.loads(not_jb.stdout)["consoles"][0]
            self.assertEqual(c_notjb["jb_state"], "not_jailbroken")
            self.assertTrue(c_notjb["online"])
            self.assertTrue(c_notjb["reachable"])
            self.assertFalse(c_notjb["pldmgr_open"])
            self.assertFalse(c_notjb["elfldr_open"])
            self.assertFalse(c_notjb["ftp_open"])

            # 4. Offline blackhole IP must report offline with zero false positives and bounded latency
            t0 = time.monotonic()
            offline = self.run_cli(
                "probe",
                "198.51.100.1",
                extra_env={
                    "PS5BLOCK_PLDMGR_PORT": str(pm_port),
                    "PS5BLOCK_FTP_PORT": str(ftp_port),
                    "PS5BLOCK_PROBE_TIMEOUT": "1",
                },
            )
            elapsed = time.monotonic() - t0
            self.assertEqual(offline.returncode, 0, offline.stderr)
            self.assertLess(elapsed, 3.0, f"Offline probe took too long: {elapsed:.2f}s")
            c_off = json.loads(offline.stdout)["consoles"][0]
            self.assertEqual(c_off["jb_state"], "offline")
            self.assertFalse(c_off["online"])
            self.assertFalse(c_off["reachable"])
            self.assertFalse(c_off["pldmgr_open"])
            self.assertFalse(c_off["elfldr_open"])
            self.assertFalse(c_off["ftp_open"])

            # 5. Ping blocked but Payload Manager open -> still detected as jailbroken
            ping_block_dir = self.base / "ping-blocked-bin"
            ping_block_dir.mkdir()
            fake_ping = ping_block_dir / "ping"
            fake_ping.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
            fake_ping.chmod(fake_ping.stat().st_mode | stat.S_IXUSR)
            no_ping = self.run_cli(
                "probe",
                bind_ip,
                extra_env={
                    "PATH": f"{ping_block_dir}:{self.mock_bin}:{os.environ['PATH']}",
                    "PS5BLOCK_PLDMGR_PORT": str(pm_port),
                    "PS5BLOCK_FTP_PORT": str(closed_ftp),
                },
            )
            self.assertEqual(no_ping.returncode, 0, no_ping.stderr)
            c_noping = json.loads(no_ping.stdout)["consoles"][0]
            self.assertEqual(c_noping["jb_state"], "jailbroken")
            self.assertTrue(c_noping["reachable"])
            self.assertTrue(c_noping["pldmgr_open"])

            # 6. BusyBox nc (-w without -z) + BusyBox sh (OpenWrt/QWRT runtime parity)
            busybox_bin = shutil.which("busybox")
            if busybox_bin:
                bb_dir = self.base / "busybox-nc-bin"
                bb_dir.mkdir()
                bb_nc = bb_dir / "nc"
                bb_nc.write_text(f"#!/bin/sh\nexec {busybox_bin} nc \"$@\"\n", encoding="utf-8")
                bb_nc.chmod(bb_nc.stat().st_mode | stat.S_IXUSR)
                self.write_uci_kv({"ps5block.main.payload_port": str(elf_port)})
                bb_env = os.environ.copy()
                bb_env["PATH"] = f"{bb_dir}:{self.mock_bin}:{bb_env['PATH']}"
                bb_env["PS5BLOCK_STATE_DIR"] = str(self.state_dir)
                bb_env["PS5BLOCK_PLDMGR_PORT"] = str(pm_port)
                bb_env["PS5BLOCK_FTP_PORT"] = str(ftp_port)
                bb_env["PS5BLOCK_FORCE_NC_HTTP"] = "1"
                bb_env["QUIET"] = "1"

                bb_jb = subprocess.run(
                    [busybox_bin, "sh", str(PS5BLOCK_SCRIPT), "probe", bind_ip],
                    env=bb_env,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                c_bb_jb = json.loads(bb_jb.stdout)["consoles"][0]
                self.assertEqual(c_bb_jb["jb_state"], "jailbroken", c_bb_jb)
                self.assertTrue(c_bb_jb["pldmgr_open"])
                self.assertTrue(c_bb_jb["elfldr_open"])
                self.assertTrue(c_bb_jb["ftp_open"])

                bb_off = subprocess.run(
                    [busybox_bin, "sh", str(PS5BLOCK_SCRIPT), "probe", "198.51.100.1"],
                    env=bb_env,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                c_bb_off = json.loads(bb_off.stdout)["consoles"][0]
                self.assertEqual(c_bb_off["jb_state"], "offline", c_bb_off)
                self.assertFalse(c_bb_off["pldmgr_open"])
                self.assertFalse(c_bb_off["elfldr_open"])
                self.assertFalse(c_bb_off["ftp_open"])

            # 7. End-to-end status-json with minimal jshn.sh shim (verifies stale ARP vs live offline & live jailbroken)
            jshn_shim = self.base / "jshn.sh"
            jshn_shim.write_text(
                "#!/bin/sh\n"
                "JSHN_PY='import json, sys\n"
                "ops = [line.split(\"\\t\", 2) for line in sys.stdin.read().splitlines() if line]\n"
                "root = {}\n"
                "stack = [root]\n"
                "for op in ops:\n"
                "    kind = op[0]\n"
                "    if kind == \"obj\":\n"
                "        k = op[1]; node = {}\n"
                "        cur = stack[-1]\n"
                "        if isinstance(cur, list): cur.append(node)\n"
                "        else: cur[k] = node\n"
                "        stack.append(node)\n"
                "    elif kind == \"arr\":\n"
                "        k = op[1]; node = []\n"
                "        cur = stack[-1]\n"
                "        if isinstance(cur, list): cur.append(node)\n"
                "        else: cur[k] = node\n"
                "        stack.append(node)\n"
                "    elif kind == \"pop\":\n"
                "        stack.pop()\n"
                "    else:\n"
                "        k, v = op[1], (op[2] if len(op) > 2 else \"\")\n"
                "        if kind == \"int\": val = int(v) if v.lstrip(\"-\").isdigit() else 0\n"
                "        elif kind == \"bool\": val = (v in (\"1\", \"true\"))\n"
                "        else: val = v\n"
                "        cur = stack[-1]\n"
                "        if isinstance(cur, list): cur.append(val)\n"
                "        else: cur[k] = val\n"
                "print(json.dumps(root))'\n"
                "json_init() { JSHN_LOG=\"$PS5BLOCK_STATE_DIR/.jshn.log\"; : > \"$JSHN_LOG\"; }\n"
                "json_add_string() { printf 'str\\t%s\\t%s\\n' \"$1\" \"$2\" >> \"$JSHN_LOG\"; }\n"
                "json_add_int() { printf 'int\\t%s\\t%s\\n' \"$1\" \"$2\" >> \"$JSHN_LOG\"; }\n"
                "json_add_boolean() { printf 'bool\\t%s\\t%s\\n' \"$1\" \"$2\" >> \"$JSHN_LOG\"; }\n"
                "json_add_object() { printf 'obj\\t%s\\n' \"$1\" >> \"$JSHN_LOG\"; }\n"
                "json_close_object() { printf 'pop\\n' >> \"$JSHN_LOG\"; }\n"
                "json_add_array() { printf 'arr\\t%s\\n' \"$1\" >> \"$JSHN_LOG\"; }\n"
                "json_close_array() { printf 'pop\\n' >> \"$JSHN_LOG\"; }\n"
                "json_dump() { python3 -c \"$JSHN_PY\" < \"$JSHN_LOG\"; }\n",
                encoding="utf-8",
            )
            fake_arp = self.base / "arp"
            fake_arp.write_text(
                "IP address       HW type     Flags       HW address            Mask     Device\n"
                f"{bind_ip:<16s} 0x1         0x2         b4:1f:4d:11:22:33     *        br-lan\n"
                "198.51.100.1     0x1         0x2         54:e6:fd:44:55:66     *        br-lan\n",
                encoding="utf-8",
            )
            fake_leases = self.base / "dhcp.leases"
            fake_leases.write_text(
                f"1700000000 b4:1f:4d:11:22:33 {bind_ip} PS5-Live *\n"
                "1700000000 54:e6:fd:44:55:66 198.51.100.1 PS5-Off *\n",
                encoding="utf-8",
            )
            self.write_uci_kv({
                "ps5block.main.enabled": "1",
                "ps5block.main.mode": "ip",
                "ps5block.main.autodetect": "1",
                "ps5block.main.payload_port": str(elf_port),
                "ps5block.@console[0]": "console",
                "ps5block.@console[0].mac": "b4:1f:4d:11:22:33",
                "ps5block.@console[0].ip": bind_ip,
                "ps5block.@console[0].enabled": "1",
                "ps5block.@console[0].name": "PS5-Live",
                "ps5block.@console[1]": "console",
                "ps5block.@console[1].mac": "54:e6:fd:44:55:66",
                "ps5block.@console[1].ip": "198.51.100.1",
                "ps5block.@console[1].enabled": "1",
                "ps5block.@console[1].name": "PS5-Off",
            })
            st_env = {
                "PS5BLOCK_JSHN": str(jshn_shim),
                "PS5BLOCK_ARP": str(fake_arp),
                "PS5BLOCK_LEASES": str(fake_leases),
                "PS5BLOCK_CONNTRACK": str(self.base / "no-conntrack"),
                "PS5BLOCK_PLDMGR_PORT": str(pm_port),
                "PS5BLOCK_FTP_PORT": str(ftp_port),
                "PS5BLOCK_PROBE_TIMEOUT": "1",
            }
            st_proc = self.run_cli("status-json", extra_env=st_env)
            self.assertEqual(st_proc.returncode, 0, st_proc.stderr)
            st_json = json.loads(st_proc.stdout)
            self.assertGreater(st_json["probed_at"], 0)
            self.assertEqual(st_json["pldmgr_port"], pm_port)
            self.assertEqual(st_json["ftp_port"], ftp_port)
            by_ip = {c["ip"]: c for c in st_json["consoles"]}
            self.assertIn(bind_ip, by_ip)
            self.assertIn("198.51.100.1", by_ip)
            self.assertEqual(by_ip[bind_ip]["jb_state"], "jailbroken")
            self.assertTrue(by_ip[bind_ip]["online"])
            self.assertTrue(by_ip[bind_ip]["pldmgr_open"])
            self.assertTrue(by_ip[bind_ip]["elfldr_open"])
            self.assertTrue(by_ip[bind_ip]["ftp_open"])
            # Stale ARP 0x2 must NOT fool live monitoring into showing offline console as online
            self.assertTrue(by_ip["198.51.100.1"]["arp_online"])
            self.assertFalse(by_ip["198.51.100.1"]["online"])
            self.assertFalse(by_ip["198.51.100.1"]["reachable"])
            self.assertEqual(by_ip["198.51.100.1"]["jb_state"], "offline")

            # Verify PS5BLOCK_SKIP_PROBE=1 falls back to unknown + ARP online immediately
            st_skip = self.run_cli("status-json", extra_env={**st_env, "PS5BLOCK_SKIP_PROBE": "1"})
            self.assertEqual(st_skip.returncode, 0, st_skip.stderr)
            skip_json = json.loads(st_skip.stdout)
            self.assertEqual(skip_json["probed_at"], 0)
            skip_by_ip = {c["ip"]: c for c in skip_json["consoles"]}
            self.assertEqual(skip_by_ip["198.51.100.1"]["jb_state"], "unknown")
            self.assertTrue(skip_by_ip["198.51.100.1"]["online"])
        finally:
            pm_server.shutdown()
            pm_server.server_close()
            elf_sock.close()
            ftp_sock.close()


    def test_ipv6_ruleset_strict_and_redirect_across_modes(self) -> None:
        fake_ubus = self.mock_bin / "ubus"
        fake_ubus.write_text(
            "#!/bin/sh\n"
            'echo \'{"l3_device":"br-lan","ipv4-address":[{"address":"192.168.3.1"}]}\'\n',
            encoding="utf-8",
        )
        fake_ubus.chmod(fake_ubus.stat().st_mode | stat.S_IXUSR)

        fake_jf = self.mock_bin / "jsonfilter"
        fake_jf.write_text(
            "#!/bin/sh\n"
            'case "$*" in\n'
            '  *l3_device*) echo "br-lan" ;;\n'
            '  *ipv4-address*) echo "192.168.3.1" ;;\n'
            "esac\n",
            encoding="utf-8",
        )
        fake_jf.chmod(fake_jf.stat().st_mode | stat.S_IXUSR)

        # 1. mode=ip, force_dns=1, jb_host_enabled=1: IPv4 PS5 -> :5553, LAN IPv6 -> update-only :5554 (zero main dnsmasq dependency)
        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "ip",
            "ps5block.main.force_dns": "1",
            "ps5block.main.dns_strict": "0",
            "ps5block.main.jb_host_enabled": "1",
            "ps5block.main.l3_block": "1",
            "ps5block.@console[0]": "console",
            "ps5block.@console[0].ip": "192.168.3.110",
            "ps5block.@console[0].enabled": "1",
            "dhcp.@dnsmasq[0].port": "5353",
        })
        rs_ip = self.run_cli("ruleset")
        self.assertEqual(rs_ip.returncode, 0, rs_ip.stderr)
        self.assertIn(
            'iifname @lan_if meta nfproto ipv4 ip saddr @console_ips meta l4proto { tcp, udp } th dport 53 counter redirect to :5553 comment "force_dns"',
            rs_ip.stdout,
        )
        self.assertIn(
            'iifname @lan_if meta nfproto ipv6 meta l4proto { tcp, udp } th dport 53 counter redirect to :5554 comment "force_dns_v6_lan"',
            rs_ip.stdout,
        )
        self.assertNotIn("redirect to :5353", rs_ip.stdout)
        self.assertIn('comment "force_dns_v6_lan_pkts"', rs_ip.stdout)
        self.assertIn('comment "force_dns_v6_lan_leak"', rs_ip.stdout)
        self.assertIn('comment "l3_v6_lan"', rs_ip.stdout)

        # 2. mode=ip + dns_strict=1 drops external IPv4/IPv6 :53 and steers local :53 to :5553 (v4) / :5554 (v6)
        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "ip",
            "ps5block.main.force_dns": "1",
            "ps5block.main.dns_strict": "1",
            "ps5block.main.jb_host_enabled": "1",
            "ps5block.@console[0]": "console",
            "ps5block.@console[0].ip": "192.168.3.110",
            "ps5block.@console[0].enabled": "1",
        })
        rs_strict = self.run_cli("ruleset")
        self.assertEqual(rs_strict.returncode, 0, rs_strict.stderr)
        self.assertIn(
            'iifname @lan_if meta nfproto ipv6 meta l4proto { tcp, udp } th dport 53 fib daddr type != local counter drop comment "dns_strict_v6_lan"',
            rs_strict.stdout,
        )
        self.assertIn(
            'iifname @lan_if meta nfproto ipv4 ip saddr @console_ips meta l4proto { tcp, udp } th dport 53 fib daddr type local counter redirect to :5553 comment "dns_local"',
            rs_strict.stdout,
        )
        self.assertIn(
            'iifname @lan_if meta nfproto ipv6 meta l4proto { tcp, udp } th dport 53 fib daddr type local counter redirect to :5554 comment "dns_v6_guard_local"',
            rs_strict.stdout,
        )
        self.assertNotIn('comment "force_dns_v6_lan"', rs_strict.stdout)

        # 3. mode=mac + jb_host_enabled=1 + repeater_block=1: PS5 dual-stack -> :5553, repeater -> update-only :5554 (never hijacks non-PS5 jb-host)
        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "mac",
            "ps5block.main.force_dns": "1",
            "ps5block.main.dns_strict": "0",
            "ps5block.main.jb_host_enabled": "1",
            "ps5block.main.dns_server": "1.1.1.1",
            "ps5block.main.repeater_block": "1",
            "ps5block.main.repeater_mac": "aa:bb:cc:dd:ee:ff",
            "ps5block.@console[0]": "console",
            "ps5block.@console[0].mac": "b4:1f:4d:11:22:33",
            "ps5block.@console[0].enabled": "1",
            "dhcp.@dnsmasq[0].port": "5300",
        })
        rs_mac = self.run_cli("ruleset")
        self.assertEqual(rs_mac.returncode, 0, rs_mac.stderr)
        self.assertIn(
            'iifname @lan_if ether saddr @consoles meta nfproto ipv6 meta l4proto { tcp, udp } th dport 53 counter redirect to :5553 comment "force_dns_v6"',
            rs_mac.stdout,
        )
        self.assertIn(
            'iifname @lan_if meta nfproto ipv4 ether saddr @repeater_macs meta l4proto { tcp, udp } th dport 53 counter redirect to :5554 comment "rep_force_dns"',
            rs_mac.stdout,
        )
        self.assertIn(
            'iifname @lan_if ether saddr @repeater_macs meta nfproto ipv6 meta l4proto { tcp, udp } th dport 53 counter redirect to :5554 comment "rep_force_dns_v6"',
            rs_mac.stdout,
        )

        # 4. mode=global: dual-stack LAN -> isolated :5553
        for label, extra in (
            ("global+custom_dns", {"ps5block.main.jb_host_enabled": "0", "ps5block.main.dns_server": "8.8.8.8"}),
            ("global+jb", {"ps5block.main.jb_host_enabled": "1"}),
        ):
            self.write_uci_kv({
                "ps5block.main.enabled": "1",
                "ps5block.main.mode": "global",
                "ps5block.main.global_force_dns": "1",
                "ps5block.main.global_dns_strict": "0",
                **extra,
            })
            rs_glob = self.run_cli("ruleset")
            self.assertEqual(rs_glob.returncode, 0, rs_glob.stderr)
            self.assertIn(
                'iifname @lan_if meta nfproto ipv6 meta l4proto { tcp, udp } th dport 53 counter redirect to :5553 comment "force_dns_v6"',
                rs_glob.stdout,
                label,
            )

        # BusyBox sh parity on ruleset generation
        busybox_bin = shutil.which("busybox")
        if busybox_bin:
            bb_env = os.environ.copy()
            bb_env["PATH"] = f"{self.mock_bin}:{bb_env['PATH']}"
            bb_env["PS5BLOCK_STATE_DIR"] = str(self.state_dir)
            bb_env["QUIET"] = "1"
            bb_rs = subprocess.run(
                [busybox_bin, "sh", str(PS5BLOCK_SCRIPT), "ruleset"],
                env=bb_env,
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn('redirect to :5553 comment "force_dns_v6"', bb_rs.stdout)

    def test_v233_orthogonal_dns_dualstack_upstream_and_lan_only(self) -> None:
        fake_ubus = self.mock_bin / "ubus"
        fake_ubus.write_text(
            "#!/bin/sh\n"
            'echo \'{"l3_device":"br-lan","ipv4-address":[{"address":"192.168.3.1"}]}\'\n',
            encoding="utf-8",
        )
        fake_ubus.chmod(fake_ubus.stat().st_mode | stat.S_IXUSR)

        fake_jf = self.mock_bin / "jsonfilter"
        fake_jf.write_text(
            "#!/bin/sh\n"
            'case "$*" in\n'
            '  *l3_device*) echo "br-lan" ;;\n'
            '  *ipv4-address*) echo "192.168.3.1" ;;\n'
            "esac\n",
            encoding="utf-8",
        )
        fake_jf.chmod(fake_jf.stat().st_mode | stat.S_IXUSR)

        # 1. Dual-stack :5553 and pure-update :5554 config contracts (zero loopback, cache-size=0, interface=br-lan)
        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "ip",
            "ps5block.main.jb_host_enabled": "1",
            "ps5block.main.dns_block": "1",
            "ps5block.main.blocklist": "all",
            "dhcp.@dnsmasq[0].port": "5353",
        })
        share_env = {"PS5BLOCK_SHARE": str(REPO_ROOT / "src/usr/share/ps5block")}
        c5553 = self.run_cli("dns-forwarder-conf", extra_env=share_env)
        self.assertEqual(c5553.returncode, 0, c5553.stderr)
        self.assertIn("port=5553", c5553.stdout)
        self.assertIn("bind-dynamic", c5553.stdout)
        self.assertIn("except-interface=lo", c5553.stdout)
        self.assertIn("interface=br-lan", c5553.stdout)
        self.assertIn("cache-size=0", c5553.stdout)
        self.assertNotIn("listen-address=127.0.0.1", c5553.stdout)
        self.assertNotIn("listen-address=::1", c5553.stdout)
        self.assertIn("host-record=manuals.playstation.net,192.168.3.1", c5553.stdout)

        c5554 = self.run_cli("dns-v6-guard-conf", extra_env=share_env)
        self.assertEqual(c5554.returncode, 0, c5554.stderr)
        self.assertIn("port=5554", c5554.stdout)
        self.assertIn("bind-dynamic", c5554.stdout)
        self.assertIn("except-interface=lo", c5554.stdout)
        self.assertIn("interface=br-lan", c5554.stdout)
        self.assertIn("cache-size=0", c5554.stdout)
        self.assertIn("address=/update.playstation.net/", c5554.stdout)
        self.assertNotIn("address=/playstation.com/", c5554.stdout)
        self.assertNotIn("address=/psndl.net/", c5554.stdout)
        self.assertNotIn("host-record=", c5554.stdout)

        # 2. Smart upstream_dns_target across AdGuardHome(:53), OpenClash redir=2(:7874), Nikki(:1053), and fallback(:5353)
        fake_ss = self.mock_bin / "ss"
        fake_ss.write_text(
            "#!/bin/sh\n"
            'printf "udp UNCONN 0 0 0.0.0.0:53 0.0.0.0:*\\n"\n',
            encoding="utf-8",
        )
        fake_ss.chmod(fake_ss.stat().st_mode | stat.S_IXUSR)
        fake_pidof = self.mock_bin / "pidof"
        fake_pidof.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        fake_pidof.chmod(fake_pidof.stat().st_mode | stat.S_IXUSR)

        # AdGuardHome / SmartDNS / MosDNS owning :53 while dnsmasq moved to :5353
        up_agh = self.run_cli("upstream-dns")
        self.assertEqual(up_agh.stdout.strip(), "127.0.0.1#53")

        # OpenClash redir=2 (:7874)
        fake_pidof.write_text('#!/bin/sh\n[ "$1" = "clash_meta" ] && { echo 123; exit 0; }\nexit 1\n', encoding="utf-8")
        self.write_uci_kv({
            "openclash.config.enable_redirect_dns": "2",
            "openclash.config.dns_port": "7874",
            "dhcp.@dnsmasq[0].port": "5353",
        })
        up_oc2 = self.run_cli("upstream-dns")
        self.assertEqual(up_oc2.stdout.strip(), "127.0.0.1#7874")

        # Nikki / Mihomo (:1053)
        fake_pidof.write_text('#!/bin/sh\n[ "$1" = "mihomo" ] && { echo 456; exit 0; }\nexit 1\n', encoding="utf-8")
        self.write_uci_kv({
            "nikki.mixin.dns_port": "1053",
            "dhcp.@dnsmasq[0].port": "5353",
        })
        up_nikki = self.run_cli("upstream-dns")
        self.assertEqual(up_nikki.stdout.strip(), "127.0.0.1#1053")

        # Fallback to main_dns_port when no loopback :53 listener exists
        fake_pidof.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        fake_ss.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        self.write_uci_kv({"dhcp.@dnsmasq[0].port": "5353"})
        up_fb = self.run_cli("upstream-dns")
        self.assertEqual(up_fb.stdout.strip(), "127.0.0.1#5353")

        # 3. L3 host separation: psndl.net excluded from BOTH l3-hosts and l3-v6-hosts; l3-v6-hosts has zero generic apex web domains
        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.blocklist": "all",
            "ps5block.main.jb_host_enabled": "1",
        })
        l3_all = self.run_cli("l3-hosts", extra_env=share_env).stdout.splitlines()
        l3_v6 = self.run_cli("l3-v6-hosts", extra_env=share_env).stdout.splitlines()
        for bad_shared in ("psndl.net", "a192.d.akamai.net", "sony.akadns.net"):
            self.assertNotIn(bad_shared, l3_all)
            self.assertNotIn(bad_shared, l3_v6)
        for non_update in ("playstation.com", "playstation.net", "ribob01.net", "sonyentertainmentnetwork.com"):
            self.assertNotIn(non_update, l3_v6)
        self.assertIn("dus01.ps5.update.playstation.net", l3_v6)
        self.assertIn("gs2.ww.prod.dl.playstation.net", l3_v6)

        # 4. Pure LAN mode (lan_only=1) enforces prerouting -155 (ahead of OpenClash/PassWall/Nikki) + direct IPv6 cut + forward backup
        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "ip",
            "ps5block.main.lan_only": "1",
            "ps5block.@console[0]": "console",
            "ps5block.@console[0].ip": "192.168.3.110",
            "ps5block.@console[0].mac": "b4:1f:4d:11:22:33",
            "ps5block.@console[0].enabled": "1",
        })
        rs_lan_ip = self.run_cli("ruleset").stdout
        self.assertIn("chain lan_only_guard {", rs_lan_ip)
        self.assertIn("type filter hook prerouting priority -155; policy accept;", rs_lan_ip)
        self.assertIn("iifname @lan_if fib daddr type { local, broadcast, multicast } return", rs_lan_ip)
        self.assertIn("iifname @lan_if ip daddr { 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 169.254.0.0/16 } return", rs_lan_ip)
        self.assertIn("iifname @lan_if ip6 daddr { fe80::/10, fc00::/7, ff00::/8 } return", rs_lan_ip)
        self.assertIn("b4:1f:4d:11:22:33", rs_lan_ip)
        self.assertIn('iifname @lan_if ip saddr @console_ips counter drop comment "lan_only_v4"', rs_lan_ip)
        self.assertIn('iifname @lan_if meta nfproto ipv6 ether saddr @consoles counter drop comment "lan_only_v6"', rs_lan_ip)
        self.assertIn('iifname @lan_if oifname != @lan_if ip saddr @console_ips counter drop comment "lan_only_v4_fwd"', rs_lan_ip)
        self.assertIn('iifname != @lan_if oifname @lan_if ip daddr @console_ips meta l4proto tcp counter reject with tcp reset comment "lan_only_v4_in"', rs_lan_ip)

        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "mac",
            "ps5block.main.lan_only": "1",
            "ps5block.@console[0]": "console",
            "ps5block.@console[0].mac": "b4:1f:4d:11:22:33",
            "ps5block.@console[0].enabled": "1",
        })
        rs_lan_mac = self.run_cli("ruleset").stdout
        self.assertIn('iifname @lan_if ether saddr @consoles counter drop comment "lan_only_mac"', rs_lan_mac)
        self.assertIn('iifname @lan_if oifname != @lan_if ether saddr @consoles counter drop comment "lan_only_mac_fwd"', rs_lan_mac)

        # 5. Live liveness guard (--live) & do_apply(): NEVER redirect LAN DNS into dead :5553/:5554 when dnsmasq fails to start
        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "ip",
            "ps5block.main.dns_block": "1",
            "ps5block.main.force_dns": "1",
            "ps5block.main.jb_host_enabled": "0",
            "ps5block.main.l3_block": "0",
            "ps5block.@console[0]": "console",
            "ps5block.@console[0].ip": "192.168.3.110",
            "ps5block.@console[0].enabled": "1",
        })
        rs_dead_live = self.run_cli("ruleset", "--live").stdout
        self.assertNotIn("redirect to :5553", rs_dead_live)
        self.assertNotIn("redirect to :5554", rs_dead_live)
        self.assertNotIn('comment "force_dns_leak"', rs_dead_live)
        self.assertNotIn('comment "force_dns_v6_lan_leak"', rs_dead_live)

        fake_dm_fail = self.mock_bin / "dnsmasq"
        fake_dm_fail.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        fake_dm_fail.chmod(fake_dm_fail.stat().st_mode | stat.S_IXUSR)
        fake_nft_ok = self.mock_bin / "nft"
        fake_nft_ok.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
        fake_nft_ok.chmod(fake_nft_ok.stat().st_mode | stat.S_IXUSR)
        cron_log = self.base / "cron-init.log"
        fake_cron_init = self.base / "fake-cron-init"
        fake_cron_init.write_text(f"#!/bin/sh\nprintf '%s\\n' \"$*\" >> '{cron_log}'\n", encoding="utf-8")
        fake_cron_init.chmod(fake_cron_init.stat().st_mode | stat.S_IXUSR)
        apply_fail = self.run_cli("apply", extra_env={**share_env, "PS5BLOCK_CRON_INIT": str(fake_cron_init)})
        self.assertNotEqual(apply_fail.returncode, 0)
        err_txt = (self.state_dir / "error").read_text(encoding="utf-8")
        self.assertIn("failed to start", err_txt)
        rs_written = (self.state_dir / "ruleset.nft").read_text(encoding="utf-8")
        self.assertNotIn("redirect to :5553", rs_written)
        self.assertNotIn("redirect to :5554", rs_written)
        self.assertTrue((self.base / "crontabs" / "root").exists())
        self.assertIn("restart", cron_log.read_text(encoding="utf-8"))
        # Regression guard: unprivileged cron_sync without PS5BLOCK_CRON_INIT on non-OpenWrt host must never invoke /etc/init.d/cron
        unwritable_apply = self.run_cli(
            "apply",
            extra_env={
                **share_env,
                "PS5BLOCK_CRON_FILE": "/proc/nonexistent/ps5block-cron",
                "PS5BLOCK_CRON_INIT": "",
            },
        )
        self.assertNotEqual(unwritable_apply.returncode, 0)
        fake_dm_fail.unlink()
        fake_nft_ok.unlink()

        # 6. UCI mismatch regressions:
        # 6A: mode=ip + repeater_block=1 + dns_block=0 + force_dns=0 -> :5554 IS needed; without running :5554 (--live), no dead rep_dns_local emitted
        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "ip",
            "ps5block.main.dns_block": "0",
            "ps5block.main.force_dns": "0",
            "ps5block.main.repeater_block": "1",
            "ps5block.main.repeater_mac": "aa:bb:cc:dd:ee:ff",
        })
        rs_6a_live = self.run_cli("ruleset", "--live").stdout
        self.assertNotIn("redirect to :5554", rs_6a_live)
        rs_6a_preview = self.run_cli("ruleset").stdout
        self.assertIn('rep_dns_local', rs_6a_preview)

        # 6B: jb=0 + dns_block=0 + force_dns=1 + empty dns_server -> no :5553 redirect AND no silent force_dns_leak drop
        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "mac",
            "ps5block.main.jb_host_enabled": "0",
            "ps5block.main.dns_block": "0",
            "ps5block.main.force_dns": "1",
            "ps5block.@console[0]": "console",
            "ps5block.@console[0].mac": "b4:1f:4d:11:22:33",
            "ps5block.@console[0].enabled": "1",
        })
        rs_6b = self.run_cli("ruleset").stdout
        self.assertNotIn("redirect to :5553", rs_6b)
        self.assertNotIn('comment "force_dns_leak"', rs_6b)
        self.assertNotIn('comment "force_dns_v6_leak"', rs_6b)

        # 7. upstream_dns_target scope suffix (%lo) and LAN-IP-only :53 fallback when dnsmasq port=0
        fake_ss.write_text(
            "#!/bin/sh\n"
            'printf "udp UNCONN 0 0 127.0.0.53%%lo:53 0.0.0.0:*\\n"\n',
            encoding="utf-8",
        )
        self.write_uci_kv({"dhcp.@dnsmasq[0].port": "5353"})
        self.assertEqual(self.run_cli("upstream-dns").stdout.strip(), "127.0.0.1#5353")

        fake_ss.write_text(
            "#!/bin/sh\n"
            'printf "udp UNCONN 0 0 127.0.0.1%%lo:53 0.0.0.0:*\\n"\n',
            encoding="utf-8",
        )
        self.assertEqual(self.run_cli("upstream-dns").stdout.strip(), "127.0.0.1#53")

        fake_ss.write_text(
            "#!/bin/sh\n"
            'printf "udp UNCONN 0 0 192.168.3.1:53 0.0.0.0:*\\n"\n',
            encoding="utf-8",
        )
        self.write_uci_kv({"dhcp.@dnsmasq[0].port": "0"})
        self.assertEqual(self.run_cli("upstream-dns").stdout.strip(), "192.168.3.1#53")

        # 8. status_json force_dns.active must stay False when only dns_local is loaded (strict=1 / force_dns=0),
        #    and status_text must print lan_only and probe_target instead of main_port
        fake_nft_st = self.mock_bin / "nft"
        fake_nft_st.write_text(
            "#!/bin/sh\n"
            'if [ "$1" = "list" ] && [ "$2" = "table" ] && [ "$3" = "inet" ] && [ "$4" = "ps5block" ]; then\n'
            '  printf "table inet ps5block {\\n  chain dns_redirect {\\n    iifname @lan_if meta nfproto ipv4 ip saddr @console_ips meta l4proto { tcp, udp } th dport 53 fib daddr type local counter packets 3 bytes 240 redirect to :5553 comment \\"dns_local\\"\\n  }\\n  chain lan_only_guard {\\n    iifname @lan_if ip saddr @console_ips counter packets 11 bytes 880 drop comment \\"lan_only_v4\\"\\n    iifname @lan_if meta nfproto ipv6 ether saddr @consoles counter packets 4 bytes 320 drop comment \\"lan_only_v6\\"\\n  }\\n}\\n"\n'
            '  exit 0\n'
            'fi\n'
            'exit 0\n',
            encoding="utf-8",
        )
        fake_nft_st.chmod(fake_nft_st.stat().st_mode | stat.S_IXUSR)
        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "ip",
            "ps5block.main.force_dns": "0",
            "ps5block.main.dns_strict": "1",
            "ps5block.main.lan_only": "1",
            "ps5block.main.dns_block": "1",
            "dhcp.@dnsmasq[0].port": "5353",
        })
        jshn_shim = self.base / "jshn-v233.sh"
        jshn_shim.write_text(
            (REPO_ROOT / "tests/test_router_autoload.py").read_text(encoding="utf-8")[:0],
            encoding="utf-8",
        )
        # Verify status_json via Python jshn shim (reuse real python3 json builder)
        jshn_shim.write_text(
            'JSHN_LOG="$PS5BLOCK_STATE_DIR/jshn.ops"\n'
            'json_init() { : > "$JSHN_LOG"; }\n'
            'json_add_object() { printf "OBJ_START\\t%s\\n" "$1" >> "$JSHN_LOG"; }\n'
            'json_close_object() { printf "OBJ_END\\n" >> "$JSHN_LOG"; }\n'
            'json_add_array() { printf "ARR_START\\t%s\\n" "$1" >> "$JSHN_LOG"; }\n'
            'json_close_array() { printf "ARR_END\\n" >> "$JSHN_LOG"; }\n'
            'json_add_string() { printf "STR\\t%s\\t%s\\n" "$1" "$(printf "%s" "$2" | tr "\\n" " ")" >> "$JSHN_LOG"; }\n'
            'json_add_int() { printf "INT\\t%s\\t%s\\n" "$1" "$2" >> "$JSHN_LOG"; }\n'
            'json_add_boolean() { printf "BOOL\\t%s\\t%s\\n" "$1" "$2" >> "$JSHN_LOG"; }\n'
            'json_dump() {\n'
            '  python3 - "$JSHN_LOG" <<\'PY\'\n'
            'import json, sys\n'
            'root = {}; stack = [root]\n'
            'for line in open(sys.argv[1], encoding="utf-8"):\n'
            '    p = line.rstrip("\\n").split("\\t")\n'
            '    op, k = p[0], (p[1] if len(p) > 1 else "")\n'
            '    v = p[2] if len(p) > 2 else ""\n'
            '    cur = stack[-1]\n'
            '    if op == "OBJ_START":\n'
            '        o = {}\n'
            '        cur.append(o) if isinstance(cur, list) else cur.__setitem__(k, o)\n'
            '        stack.append(o)\n'
            '    elif op == "ARR_START":\n'
            '        a = []\n'
            '        cur.append(a) if isinstance(cur, list) else cur.__setitem__(k, a)\n'
            '        stack.append(a)\n'
            '    elif op in ("OBJ_END", "ARR_END"):\n'
            '        stack.pop()\n'
            '    elif op == "STR":\n'
            '        cur.append(v) if isinstance(cur, list) else cur.__setitem__(k, v)\n'
            '    elif op == "INT":\n'
            '        iv = int(v) if v.lstrip("-").isdigit() else 0\n'
            '        cur.append(iv) if isinstance(cur, list) else cur.__setitem__(k, iv)\n'
            '    elif op == "BOOL":\n'
            '        bv = v in ("1", "true", "True")\n'
            '        cur.append(bv) if isinstance(cur, list) else cur.__setitem__(k, bv)\n'
            'print(json.dumps(root))\n'
            'PY\n'
            '}\n',
            encoding="utf-8",
        )
        st_proc = self.run_cli(
            "status-json",
            extra_env={
                "PS5BLOCK_JSHN": str(jshn_shim),
                "PS5BLOCK_SKIP_PROBE": "1",
                "PS5BLOCK_SHARE": str(REPO_ROOT / "src/usr/share/ps5block"),
            },
        )
        self.assertEqual(st_proc.returncode, 0, st_proc.stderr)
        st_obj = json.loads(st_proc.stdout)
        self.assertFalse(st_obj["layers"]["force_dns"]["active"])
        self.assertTrue(st_obj["layers"]["lan_only"]["active"])
        self.assertEqual(st_obj["layers"]["lan_only"]["packets"], 15)
        self.assertIn("lan_only", PS5BLOCK_SCRIPT.read_text(encoding="utf-8").split("status_text()")[1].split("pkg_manager_detect()")[0])
        self.assertIn("layers.dns.probe_target", PS5BLOCK_SCRIPT.read_text(encoding="utf-8").split("status_text()")[1].split("pkg_manager_detect()")[0])
        fake_nft_st.unlink()

    def test_dns_forwarder_bind_dynamic_port_and_ip_fallback(self) -> None:
        # Simulate early boot: ubus returns nothing, ip -4 addr returns real LAN IP on br-lan
        fake_ubus = self.mock_bin / "ubus"
        fake_ubus.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        fake_ubus.chmod(fake_ubus.stat().st_mode | stat.S_IXUSR)

        fake_ip = self.mock_bin / "ip"
        fake_ip.write_text(
            "#!/bin/sh\n"
            'if [ "$1" = "-4" ] && [ "$2" = "addr" ]; then\n'
            '  printf "7: br-lan: <BROADCAST,MULTICAST,UP,LOWER_UP>\\n    inet 192.168.3.1/24 brd 192.168.3.255 scope global br-lan\\n"\n'
            "  exit 0\n"
            "fi\n"
            "exit 1\n",
            encoding="utf-8",
        )
        fake_ip.chmod(fake_ip.stat().st_mode | stat.S_IXUSR)

        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.jb_host_enabled": "1",
            "ps5block.main.dns_block": "1",
            "ps5block.main.blocklist": "updates",
            "dhcp.@dnsmasq[0].port": "5353",
        })
        conf_proc = self.run_cli(
            "dns-forwarder-conf",
            extra_env={"PS5BLOCK_SHARE": str(REPO_ROOT / "src/usr/share/ps5block")},
        )
        self.assertEqual(conf_proc.returncode, 0, conf_proc.stderr)
        conf = conf_proc.stdout
        self.assertIn("port=5553", conf)
        self.assertIn("bind-dynamic", conf)
        self.assertNotIn("bind-interfaces", conf)
        self.assertNotIn("listen-address=127.0.0.1", conf)
        self.assertIn("listen-address=192.168.3.1", conf)
        self.assertNotIn("listen-address=192.168.1.1", conf)
        self.assertIn("server=127.0.0.1#5353", conf)
        self.assertIn("host-record=manuals.playstation.net,192.168.3.1", conf)

        # When ip -4 addr also fails, fall back to UCI network.lan.ipaddr before 192.168.1.1, and default port to 53
        fake_ip.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.jb_host_enabled": "1",
            "ps5block.main.dns_block": "0",
            "network.lan.ipaddr": "192.168.88.1/24",
        })
        conf_uci = self.run_cli(
            "dns-forwarder-conf",
            extra_env={"PS5BLOCK_SHARE": str(REPO_ROOT / "src/usr/share/ps5block")},
        )
        self.assertEqual(conf_uci.returncode, 0, conf_uci.stderr)
        self.assertIn("listen-address=192.168.88.1", conf_uci.stdout)
        self.assertIn("server=127.0.0.1#53", conf_uci.stdout)
        self.assertNotIn("listen-address=127.0.0.1", conf_uci.stdout)

    def test_status_json_openclash_hijack_and_ipv6_self_check(self) -> None:
        jshn_shim = self.base / "jshn-v6.sh"
        jshn_shim.write_text(
            "#!/bin/sh\n"
            "JSHN_PY='import json, sys\n"
            "ops = [line.split(\"\\t\", 2) for line in sys.stdin.read().splitlines() if line]\n"
            "root = {}\n"
            "stack = [root]\n"
            "for op in ops:\n"
            "    kind = op[0]\n"
            "    if kind == \"obj\":\n"
            "        k = op[1]; node = {}\n"
            "        cur = stack[-1]\n"
            "        if isinstance(cur, list): cur.append(node)\n"
            "        else: cur[k] = node\n"
            "        stack.append(node)\n"
            "    elif kind == \"arr\":\n"
            "        k = op[1]; node = []\n"
            "        cur = stack[-1]\n"
            "        if isinstance(cur, list): cur.append(node)\n"
            "        else: cur[k] = node\n"
            "        stack.append(node)\n"
            "    elif kind == \"pop\":\n"
            "        stack.pop()\n"
            "    else:\n"
            "        k, v = op[1], (op[2] if len(op) > 2 else \"\")\n"
            "        if kind == \"int\": val = int(v) if v.lstrip(\"-\").isdigit() else 0\n"
            "        elif kind == \"bool\": val = (v in (\"1\", \"true\"))\n"
            "        else: val = v\n"
            "        cur = stack[-1]\n"
            "        if isinstance(cur, list): cur.append(val)\n"
            "        else: cur[k] = val\n"
            "print(json.dumps(root))'\n"
            "json_init() { JSHN_LOG=\"$PS5BLOCK_STATE_DIR/.jshn-v6.log\"; : > \"$JSHN_LOG\"; }\n"
            "json_add_string() { printf 'str\\t%s\\t%s\\n' \"$1\" \"$2\" >> \"$JSHN_LOG\"; }\n"
            "json_add_int() { printf 'int\\t%s\\t%s\\n' \"$1\" \"$2\" >> \"$JSHN_LOG\"; }\n"
            "json_add_boolean() { printf 'bool\\t%s\\t%s\\n' \"$1\" \"$2\" >> \"$JSHN_LOG\"; }\n"
            "json_add_object() { printf 'obj\\t%s\\n' \"$1\" >> \"$JSHN_LOG\"; }\n"
            "json_close_object() { printf 'pop\\n' >> \"$JSHN_LOG\"; }\n"
            "json_add_array() { printf 'arr\\t%s\\n' \"$1\" >> \"$JSHN_LOG\"; }\n"
            "json_close_array() { printf 'pop\\n' >> \"$JSHN_LOG\"; }\n"
            "json_dump() { python3 -c \"$JSHN_PY\" < \"$JSHN_LOG\"; }\n",
            encoding="utf-8",
        )

        nft_dstnat_file = self.base / "nft_dstnat.txt"
        nft_table_file = self.base / "nft_table.txt"
        nft_upd6_file = self.base / "nft_upd6.txt"
        nslookup_log = self.base / "nslookup.log"
        nslookup_mode = self.base / "nslookup.mode"
        oc_conf = self.base / "openclash.conf"
        oc_conf.write_text("# mock openclash\n", encoding="utf-8")

        fake_pidof = self.mock_bin / "pidof"
        fake_pidof.write_text(
            "#!/bin/sh\n"
            'if [ "$1" = "clash_meta" ] && [ "${MOCK_OC_RUNNING:-1}" = "1" ]; then echo 4242; exit 0; fi\n'
            "exit 1\n",
            encoding="utf-8",
        )
        fake_pidof.chmod(fake_pidof.stat().st_mode | stat.S_IXUSR)

        fake_nft = self.mock_bin / "nft"
        fake_nft.write_text(
            "#!/bin/sh\n"
            'case "$*" in\n'
            f'  "list chain inet fw4 dstnat") cat "{nft_dstnat_file}" ;;\n'
            '  "list chain inet fw4 openclash") echo "chain openclash {}" ;;\n'
            '  "list chain inet fw4 openclash_v6") echo "chain openclash_v6 {}" ;;\n'
            '  "list chain inet fw4 openclash_mangle") echo "chain openclash_mangle {}" ;;\n'
            '  "list chain inet fw4 openclash_mangle_v6") echo "chain openclash_mangle_v6 {}" ;;\n'
            f'  "list table inet ps5block") cat "{nft_table_file}" ;;\n'
            f'  "list set inet ps5block upd6") cat "{nft_upd6_file}" ;;\n'
            '  "list set inet ps5block upd4") printf "set upd4 {\\n elements = { 1.2.3.4 }\\n}\\n" ;;\n'
            '  "list set inet ps5block doh4"|"list set inet ps5block doh6") printf "set d {\\n elements = { 1.1.1.1 }\\n}\\n" ;;\n'
            "  *) exit 1 ;;\n"
            "esac\n",
            encoding="utf-8",
        )
        fake_nft.chmod(fake_nft.stat().st_mode | stat.S_IXUSR)

        fake_nslookup = self.mock_bin / "nslookup"
        fake_nslookup.write_text(
            "#!/bin/sh\n"
            'if [ "$1" = "--help" ]; then echo "Usage: nslookup [-opt ...] [host [server]]"; exit 0; fi\n'
            f'printf "%s\\n" "$*" >> "{nslookup_log}"\n'
            f'mode="$(cat "{nslookup_mode}" 2>/dev/null)"\n'
            'case "$*" in\n'
            '  *-q=AAAA*)\n'
            '    if [ "$mode" = "aaaa_leak" ]; then\n'
            '      printf "Server:\\t127.0.0.1\\nAddress:\\t127.0.0.1#53\\n\\nName:\\tdus01.ps5.update.playstation.net\\nAddress: 2600:1408::1\\n"\n'
            "      exit 0\n"
            "    fi\n"
            '    printf "Server:\\t127.0.0.1\\nAddress:\\t127.0.0.1#53\\n\\n** server can\\047t find dus01.ps5.update.playstation.net: NXDOMAIN\\n"\n'
            "    exit 1\n"
            "    ;;\n"
            "  *)\n"
            '    printf "Server:\\t127.0.0.1\\nAddress:\\t127.0.0.1#53\\n\\n** server can\\047t find dus01.ps5.update.playstation.net: NXDOMAIN\\n"\n'
            "    exit 1\n"
            "    ;;\n"
            "esac\n",
            encoding="utf-8",
        )
        fake_nslookup.chmod(fake_nslookup.stat().st_mode | stat.S_IXUSR)

        fake_arp = self.base / "arp-v6"
        fake_arp.write_text("IP address HW type Flags HW address Mask Device\n", encoding="utf-8")
        fake_leases = self.base / "leases-v6"
        fake_leases.write_text("", encoding="utf-8")

        base_env = {
            "PS5BLOCK_JSHN": str(jshn_shim),
            "PS5BLOCK_ARP": str(fake_arp),
            "PS5BLOCK_LEASES": str(fake_leases),
            "PS5BLOCK_CONNTRACK": str(self.base / "no-conntrack"),
            "PS5BLOCK_OC_CONF": str(oc_conf),
            "PS5BLOCK_SHARE": str(REPO_ROOT / "src/usr/share/ps5block"),
            "PS5BLOCK_SKIP_PROBE": "1",
        }

        # Scenario A: Dual-stack healthy + OpenClash modern meta nfproto ipv4 / ip6 nexthdr -> :53
        nft_dstnat_file.write_text(
            'chain dstnat {\n'
            '  meta nfproto ipv4 udp dport 53 counter packets 120 bytes 9600 redirect to :53 comment "OpenClash DNS Hijack"\n'
            '  meta nfproto ipv4 tcp dport 53 counter packets 5 bytes 300 redirect to :53 comment "OpenClash DNS Hijack"\n'
            '  ip6 nexthdr udp udp dport 53 counter packets 34 bytes 2720 redirect to :53 comment "OpenClash DNS Hijack"\n'
            '}\n',
            encoding="utf-8",
        )
        nft_table_file.write_text(
            'table inet ps5block {\n'
            '  chain dns_redirect {\n'
            '    iifname @lan_if meta nfproto ipv4 ip saddr @console_ips meta l4proto { tcp, udp } th dport 53 counter packets 10 bytes 800 redirect to :5553 comment "force_dns"\n'
            '    iifname @lan_if meta nfproto ipv6 meta l4proto { tcp, udp } th dport 53 fib daddr type != local counter packets 19 bytes 1520 redirect to :5353 comment "force_dns_v6_lan"\n'
            '  }\n'
            '  chain block {\n'
            '    iifname @lan_if meta nfproto ipv6 meta l4proto { tcp, udp } th dport 53 fib daddr type != local counter packets 42 bytes 3360 comment "force_dns_v6_lan_pkts"\n'
            '    iifname @lan_if ip daddr @upd4 counter packets 3 bytes 180 drop comment "l3_v4"\n'
            '    iifname @lan_if ip6 daddr @upd6 counter packets 7 bytes 560 drop comment "l3_v6_lan"\n'
            '  }\n'
            '  chain forward_guard {\n'
            '    iifname @lan_if meta nfproto ipv6 meta l4proto { tcp, udp } th dport 53 counter packets 2 bytes 160 drop comment "force_dns_v6_lan_leak"\n'
            '  }\n'
            '}\n',
            encoding="utf-8",
        )
        nft_upd6_file.write_text(
            'set upd6 {\n'
            '  type ipv6_addr\n'
            '  elements = { 2600:1408::1, 2600:1408::2, 2600:1408::3 }\n'
            '}\n',
            encoding="utf-8",
        )
        nslookup_mode.write_text("nxdomain", encoding="utf-8")
        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "ip",
            "ps5block.main.dns_block": "1",
            "ps5block.main.force_dns": "1",
            "ps5block.main.dns_strict": "0",
            "ps5block.main.l3_block": "1",
            "ps5block.main.blocklist": "updates",
            "ps5block.@console[0]": "console",
            "ps5block.@console[0].ip": "192.168.3.110",
            "ps5block.@console[0].enabled": "1",
            "dhcp.lan.ra": "server",
            "dhcp.lan.dhcpv6": "server",
            "dhcp.cfg01411c": "dnsmasq",
            "dhcp.cfg01411c.address": "/update.playstation.net/",
            "dhcp.@dnsmasq[0].port": "5353",
            "openclash.config.en_mode": "redir-host",
            "openclash.config.enable_redirect_dns": "1",
            "openclash.config.ipv6_enable": "1",
            "openclash.config.dns_port": "7874",
        })
        st_ok = self.run_cli("status-json", extra_env=base_env)
        self.assertEqual(st_ok.returncode, 0, st_ok.stderr)
        parsed_ok = json.loads(st_ok.stdout)
        oc_ok = parsed_ok["integrations"]["openclash"]
        self.assertTrue(oc_ok["dns_hijack_v4"])
        self.assertEqual(oc_ok["dns_hijack_v4_packets"], 125)
        self.assertEqual(oc_ok["dns_hijack_v4_port"], "53")
        self.assertFalse(oc_ok["dns_hijack_v4_port_collision"])
        self.assertTrue(oc_ok["dns_hijack_v6"])
        self.assertEqual(oc_ok["dns_hijack_v6_packets"], 34)
        self.assertEqual(oc_ok["dns_hijack_v6_port"], "53")
        self.assertFalse(oc_ok["dns_hijack_v6_port_collision"])
        self.assertEqual(oc_ok["dns_coop"], "ok")

        v6_ok = parsed_ok["ipv6_check"]
        self.assertEqual(v6_ok["overall"], "ok")
        self.assertEqual(v6_ok["lan_ra"], "server")
        self.assertEqual(v6_ok["lan_dhcpv6"], "server")
        self.assertTrue(v6_ok["lan_dual_stack"])
        self.assertEqual(v6_ok["main_dns_port"], 5353)
        self.assertEqual(v6_ok["aaaa_test"], "blocked")
        self.assertEqual(v6_ok["dns_v6_rule"], "redirect_lan")
        self.assertTrue(v6_ok["dns_v6_active"])
        self.assertEqual(v6_ok["dns_v6_packets"], 42)
        self.assertEqual(v6_ok["dns_v6_leaked_dropped"], 2)
        self.assertTrue(v6_ok["l3_v6_active"])
        self.assertEqual(v6_ok["l3_v6_count"], 3)
        self.assertEqual(v6_ok["l3_v6_packets"], 7)
        self.assertTrue(v6_ok["oc_running"])
        self.assertTrue(v6_ok["oc_v6_hijack"])
        self.assertEqual(v6_ok["oc_v6_hijack_port"], "53")
        self.assertTrue(v6_ok["oc_v6_hijack_ok"])
        self.assertIn("-port=5353 -q=AAAA dus01.ps5.update.playstation.net 127.0.0.1", nslookup_log.read_text(encoding="utf-8"))
        self.assertFalse(any(w.startswith("openclash_dns_port_collision") for w in parsed_ok["warnings"]))

        # Scenario B: OpenClash IPv6 DNS hijack mistakenly points to :5553 AND AAAA resolves!
        nft_dstnat_file.write_text(
            'chain dstnat {\n'
            '  meta nfproto ipv4 udp dport 53 counter packets 10 bytes 800 redirect to :53 comment "OpenClash DNS Hijack"\n'
            '  ip6 nexthdr udp udp dport 53 counter packets 9 bytes 720 redirect to :5553 comment "OpenClash DNS Hijack"\n'
            '}\n',
            encoding="utf-8",
        )
        nslookup_mode.write_text("aaaa_leak", encoding="utf-8")
        st_bad = self.run_cli("status-json", extra_env=base_env)
        self.assertEqual(st_bad.returncode, 0, st_bad.stderr)
        parsed_bad = json.loads(st_bad.stdout)
        oc_bad = parsed_bad["integrations"]["openclash"]
        self.assertEqual(oc_bad["dns_hijack_v6_port"], "5553")
        self.assertTrue(oc_bad["dns_hijack_v6_port_collision"])
        self.assertEqual(oc_bad["dns_coop"], "port_collision")
        self.assertEqual(oc_bad["health"], "warn")
        self.assertEqual(parsed_bad["ipv6_check"]["overall"], "bad")
        self.assertEqual(parsed_bad["ipv6_check"]["aaaa_test"], "resolves")
        self.assertFalse(parsed_bad["ipv6_check"]["oc_v6_hijack_ok"])
        self.assertIn("openclash_dns_port_collision:IPv6:5553", parsed_bad["warnings"])
        self.assertIn("ipv6_aaaa_not_blocked", parsed_bad["warnings"])

        # Scenario C: IPv4-only LAN + strict mode dns_strict_v6_lan
        nft_table_file.write_text(
            'table inet ps5block {\n'
            '  chain block {\n'
            '    iifname @lan_if meta nfproto ipv4 ip saddr @console_ips meta l4proto { tcp, udp } th dport 53 fib daddr type != local counter packets 4 bytes 320 drop comment "dns_strict"\n'
            '    iifname @lan_if meta nfproto ipv6 meta l4proto { tcp, udp } th dport 53 fib daddr type != local counter packets 11 bytes 880 drop comment "dns_strict_v6_lan"\n'
            '  }\n'
            '}\n',
            encoding="utf-8",
        )
        nslookup_mode.write_text("nxdomain", encoding="utf-8")
        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "ip",
            "ps5block.main.dns_block": "1",
            "ps5block.main.dns_strict": "1",
            "ps5block.main.blocklist": "updates",
            "dhcp.lan.ra": "disabled",
            "dhcp.lan.dhcpv6": "disabled",
            "dhcp.cfg01411c": "dnsmasq",
            "dhcp.cfg01411c.address": "/update.playstation.net/",
        })
        st_v4 = self.run_cli("status-json", extra_env={**base_env, "MOCK_OC_RUNNING": "0"})
        self.assertEqual(st_v4.returncode, 0, st_v4.stderr)
        parsed_v4 = json.loads(st_v4.stdout)
        self.assertEqual(parsed_v4["ipv6_check"]["overall"], "ipv4_only")
        self.assertFalse(parsed_v4["ipv6_check"]["lan_dual_stack"])
        self.assertEqual(parsed_v4["ipv6_check"]["dns_v6_rule"], "strict_lan")
        self.assertTrue(parsed_v4["ipv6_check"]["dns_v6_active"])
        self.assertEqual(parsed_v4["ipv6_check"]["dns_v6_packets"], 11)
        self.assertEqual(parsed_v4["layers"]["dns_strict"]["packets"], 15)

    def test_qwrt_busybox_nslookup_compat_and_ipv4_collision(self) -> None:
        """Simulate real QWRT BusyBox v1.33.2 nslookup_lede semantics strictly."""
        jshn_shim = self.base / "jshn-qwrt-ns.sh"
        jshn_shim.write_text(
            "#!/bin/sh\n"
            "JSHN_PY='import json, sys\n"
            "ops = [line.split(\"\\t\", 2) for line in sys.stdin.read().splitlines() if line]\n"
            "root = {}\n"
            "stack = [root]\n"
            "for op in ops:\n"
            "    kind = op[0]\n"
            "    if kind == \"obj\":\n"
            "        k = op[1]; node = {}\n"
            "        cur = stack[-1]\n"
            "        if isinstance(cur, list): cur.append(node)\n"
            "        else: cur[k] = node\n"
            "        stack.append(node)\n"
            "    elif kind == \"arr\":\n"
            "        k = op[1]; node = []\n"
            "        cur = stack[-1]\n"
            "        if isinstance(cur, list): cur.append(node)\n"
            "        else: cur[k] = node\n"
            "        stack.append(node)\n"
            "    elif kind == \"pop\":\n"
            "        stack.pop()\n"
            "    else:\n"
            "        k, v = op[1], (op[2] if len(op) > 2 else \"\")\n"
            "        if kind == \"int\": val = int(v) if v.lstrip(\"-\").isdigit() else 0\n"
            "        elif kind == \"bool\": val = (v in (\"1\", \"true\"))\n"
            "        else: val = v\n"
            "        cur = stack[-1]\n"
            "        if isinstance(cur, list): cur.append(val)\n"
            "        else: cur[k] = val\n"
            "print(json.dumps(root))'\n"
            "json_init() { JSHN_LOG=\"$PS5BLOCK_STATE_DIR/.jshn-qwrt.log\"; : > \"$JSHN_LOG\"; }\n"
            "json_add_string() { printf 'str\\t%s\\t%s\\n' \"$1\" \"$2\" >> \"$JSHN_LOG\"; }\n"
            "json_add_int() { printf 'int\\t%s\\t%s\\n' \"$1\" \"$2\" >> \"$JSHN_LOG\"; }\n"
            "json_add_boolean() { printf 'bool\\t%s\\t%s\\n' \"$1\" \"$2\" >> \"$JSHN_LOG\"; }\n"
            "json_add_object() { printf 'obj\\t%s\\n' \"$1\" >> \"$JSHN_LOG\"; }\n"
            "json_close_object() { printf 'pop\\n' >> \"$JSHN_LOG\"; }\n"
            "json_add_array() { printf 'arr\\t%s\\n' \"$1\" >> \"$JSHN_LOG\"; }\n"
            "json_close_array() { printf 'pop\\n' >> \"$JSHN_LOG\"; }\n"
            "json_dump() { python3 -c \"$JSHN_PY\" < \"$JSHN_LOG\"; }\n",
            encoding="utf-8",
        )

        ns_log = self.base / "qwrt_nslookup.log"
        ns_mode = self.base / "qwrt_nslookup.mode"
        nft_dstnat = self.base / "qwrt_dstnat.txt"
        oc_conf = self.base / "qwrt_oc.conf"
        oc_conf.write_text("# mock oc\n", encoding="utf-8")

        # Strict QWRT BusyBox v1.33.2 nslookup_lede emulator:
        # - rejects -type=*, -port=*, lowercase -q=aaaa
        # - accepts -q=AAAA and -p <numeric_port>
        # - prints real QWRT "has AAAA address" / "*** Can't find ...: No answer" / NXDOMAIN
        fake_ns = self.mock_bin / "nslookup"
        fake_ns.write_text(
            "#!/bin/sh\n"
            'if [ "$1" = "--help" ]; then\n'
            '  printf "BusyBox v1.33.2 (2025-12-01 00:00:00 UTC) multi-call binary.\\n\\nUsage: nslookup HOST [SERVER]\\n"\n'
            "  exit 0\n"
            "fi\n"
            f'printf "%s\\n" "$*" >> "{ns_log}"\n'
            "qtype=''\n"
            "port='53'\n"
            "host=''\n"
            "while [ $# -gt 0 ]; do\n"
            '  case "$1" in\n'
            '    -type=*)\n'
            '      echo "nslookup: invalid number \x27${1#-t}\x27" >&2\n'
            "      exit 1\n"
            "      ;;\n"
            '    -port=*)\n'
            '      echo "nslookup: invalid number \x27${1#-p}\x27" >&2\n'
            "      exit 1\n"
            "      ;;\n"
            '    -p)\n'
            "      shift\n"
            '      case "$1" in ""|*[!0-9]*) echo "nslookup: invalid number \x27$1\x27" >&2; exit 1 ;; esac\n'
            '      port="$1"\n'
            "      ;;\n"
            '    -q=*)\n'
            '      qt="${1#-q=}"\n'
            '      case "$qt" in\n'
            "        A|AAAA|CNAME|MX|NS|PTR|SOA|SRV|TXT|ANY) qtype=\"$qt\" ;;\n"
            '        *) echo "Invalid query type \\"$qt\\"" >&2; exit 1 ;;\n'
            "      esac\n"
            "      ;;\n"
            '    -*)\n'
            '      echo "nslookup: unrecognized option: $1" >&2\n'
            "      exit 1\n"
            "      ;;\n"
            "    *)\n"
            '      [ -z "$host" ] && host="$1"\n'
            "      ;;\n"
            "  esac\n"
            "  shift\n"
            "done\n"
            f'mode="$(cat "{ns_mode}" 2>/dev/null)"\n'
            'if [ "$qtype" = "AAAA" ]; then\n'
            '  case "$mode" in\n'
            "    has_aaaa)\n"
            '      printf "Server:\\t\\t127.0.0.1\\nAddress:\\t127.0.0.1:%s\\n\\n%s\\thas AAAA address 2606:4700:10::6814:179a\\n" "$port" "$host"\n'
            "      exit 0\n"
            "      ;;\n"
            "    no_answer)\n"
            '      printf "Server:\\t\\t127.0.0.1\\nAddress:\\t127.0.0.1:%s\\n\\n*** Can\\047t find %s: No answer\\n" "$port" "$host"\n'
            "      exit 1\n"
            "      ;;\n"
            "    *)\n"
            '      printf "Server:\\t\\t127.0.0.1\\nAddress:\\t127.0.0.1:%s\\n\\n** server can\\047t find %s: NXDOMAIN\\n" "$port" "$host"\n'
            "      exit 1\n"
            "      ;;\n"
            "  esac\n"
            "else\n"
            '  printf "Server:\\t\\t127.0.0.1\\nAddress:\\t127.0.0.1:%s\\n\\n** server can\\047t find %s: NXDOMAIN\\n" "$port" "$host"\n'
            "  exit 1\n"
            "fi\n",
            encoding="utf-8",
        )
        fake_ns.chmod(fake_ns.stat().st_mode | stat.S_IXUSR)

        fake_pidof = self.mock_bin / "pidof"
        fake_pidof.write_text("#!/bin/sh\n[ \"$1\" = \"clash_meta\" ] && echo 5151 && exit 0\nexit 1\n", encoding="utf-8")
        fake_pidof.chmod(fake_pidof.stat().st_mode | stat.S_IXUSR)

        fake_nft = self.mock_bin / "nft"
        fake_nft.write_text(
            "#!/bin/sh\n"
            'case "$*" in\n'
            f'  "list chain inet fw4 dstnat") cat "{nft_dstnat}" ;;\n'
            '  "list chain inet fw4 openclash") echo "chain openclash {}" ;;\n'
            '  "list chain inet fw4 openclash_v6") echo "chain openclash_v6 {}" ;;\n'
            '  "list table inet ps5block")\n'
            '    printf "table inet ps5block {\\n  chain dns_redirect {\\n    iifname @lan_if meta nfproto ipv6 meta l4proto { tcp, udp } th dport 53 fib daddr type != local counter packets 5 bytes 400 redirect to :5353 comment \\"force_dns_v6_lan\\"\\n  }\\n  chain block {\\n    iifname @lan_if ip6 daddr @upd6 counter packets 2 bytes 160 drop comment \\"l3_v6_lan\\"\\n  }\\n}\\n"\n'
            "    ;;\n"
            '  "list set inet ps5block upd6") printf "set upd6 {\\n  elements = { 2600:1408::1 }\\n}\\n" ;;\n'
            '  "list set inet ps5block upd4") printf "set upd4 {\\n  elements = { 1.2.3.4 }\\n}\\n" ;;\n'
            '  "list set inet ps5block doh4"|"list set inet ps5block doh6") printf "set d {\\n  elements = { 1.1.1.1 }\\n}\\n" ;;\n'
            "  *) exit 1 ;;\n"
            "esac\n",
            encoding="utf-8",
        )
        fake_nft.chmod(fake_nft.stat().st_mode | stat.S_IXUSR)

        fake_arp = self.base / "arp-qwrt"
        fake_arp.write_text("IP address HW type Flags HW address Mask Device\n", encoding="utf-8")
        fake_leases = self.base / "leases-qwrt"
        fake_leases.write_text("", encoding="utf-8")

        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "ip",
            "ps5block.main.dns_block": "1",
            "ps5block.main.force_dns": "1",
            "ps5block.main.dns_strict": "0",
            "ps5block.main.l3_block": "1",
            "ps5block.main.blocklist": "updates",
            "dhcp.lan.ra": "server",
            "dhcp.lan.dhcpv6": "server",
            "dhcp.cfg01411c": "dnsmasq",
            "dhcp.cfg01411c.address": "/update.playstation.net/",
            "dhcp.@dnsmasq[0].port": "5353",
            "openclash.config.en_mode": "redir-host",
            "openclash.config.enable_redirect_dns": "1",
            "openclash.config.ipv6_enable": "1",
            "openclash.config.dns_port": "7874",
        })

        env = {
            "PS5BLOCK_JSHN": str(jshn_shim),
            "PS5BLOCK_ARP": str(fake_arp),
            "PS5BLOCK_LEASES": str(fake_leases),
            "PS5BLOCK_CONNTRACK": str(self.base / "no-conntrack"),
            "PS5BLOCK_OC_CONF": str(oc_conf),
            "PS5BLOCK_SHARE": str(REPO_ROOT / "src/usr/share/ps5block"),
            "PS5BLOCK_SKIP_PROBE": "1",
        }

        nft_dstnat.write_text(
            'chain dstnat {\n'
            '  meta nfproto ipv4 udp dport 53 counter packets 20 bytes 1600 redirect to :53 comment "OpenClash DNS Hijack"\n'
            '  ip6 nexthdr udp udp dport 53 counter packets 10 bytes 800 redirect to :53 comment "OpenClash DNS Hijack"\n'
            '}\n',
            encoding="utf-8",
        )

        # 1. QWRT NXDOMAIN on custom port 5353 (-p 5353 -q=AAAA)
        ns_mode.write_text("nxdomain", encoding="utf-8")
        proc_nx = self.run_cli("status-json", extra_env=env)
        self.assertEqual(proc_nx.returncode, 0, proc_nx.stderr)
        st_nx = json.loads(proc_nx.stdout)
        self.assertEqual(st_nx["ipv6_check"]["aaaa_test"], "blocked")
        self.assertEqual(st_nx["ipv6_check"]["overall"], "ok")
        self.assertEqual(st_nx["layers"]["dns"]["test"], "blocked")
        logged = ns_log.read_text(encoding="utf-8")
        self.assertIn("-p 5353 -q=AAAA dus01.ps5.update.playstation.net 127.0.0.1", logged)
        self.assertNotIn("-type=", logged)
        self.assertNotIn("-port=", logged)

        # 2. QWRT real AAAA leak format ("<host>\thas AAAA address <ipv6>") -> resolves + bad
        ns_mode.write_text("has_aaaa", encoding="utf-8")
        proc_leak = self.run_cli("status-json", extra_env=env)
        self.assertEqual(proc_leak.returncode, 0, proc_leak.stderr)
        st_leak = json.loads(proc_leak.stdout)
        self.assertEqual(st_leak["ipv6_check"]["aaaa_test"], "resolves")
        self.assertEqual(st_leak["ipv6_check"]["overall"], "bad")
        self.assertIn("ipv6_aaaa_not_blocked", st_leak["warnings"])

        # 3. QWRT "*** Can't find ...: No answer" (NOERROR/NODATA) -> nodata + bad
        ns_mode.write_text("no_answer", encoding="utf-8")
        proc_nodata = self.run_cli("status-json", extra_env=env)
        self.assertEqual(proc_nodata.returncode, 0, proc_nodata.stderr)
        st_nodata = json.loads(proc_nodata.stdout)
        self.assertEqual(st_nodata["ipv6_check"]["aaaa_test"], "nodata")
        self.assertEqual(st_nodata["ipv6_check"]["overall"], "bad")
        self.assertIn("ipv6_aaaa_not_blocked", st_nodata["warnings"])

        # 4. IPv4-only OpenClash :5553 collision (v4 -> :5553, v6 -> :53) -> bad + IPv4 warning
        ns_mode.write_text("nxdomain", encoding="utf-8")
        nft_dstnat.write_text(
            'chain dstnat {\n'
            '  meta nfproto ipv4 udp dport 53 counter packets 20 bytes 1600 redirect to :5553 comment "OpenClash DNS Hijack"\n'
            '  ip6 nexthdr udp udp dport 53 counter packets 10 bytes 800 redirect to :53 comment "OpenClash DNS Hijack"\n'
            '}\n',
            encoding="utf-8",
        )
        proc_v4col = self.run_cli("status-json", extra_env=env)
        self.assertEqual(proc_v4col.returncode, 0, proc_v4col.stderr)
        st_v4col = json.loads(proc_v4col.stdout)
        self.assertFalse(st_v4col["ipv6_check"]["oc_v4_hijack_ok"])
        self.assertTrue(st_v4col["ipv6_check"]["oc_v6_hijack_ok"])
        self.assertEqual(st_v4col["ipv6_check"]["oc_v4_hijack_port"], "5553")
        self.assertEqual(st_v4col["ipv6_check"]["oc_v6_hijack_port"], "53")
        self.assertEqual(st_v4col["ipv6_check"]["overall"], "bad")
        self.assertIn("openclash_dns_port_collision:IPv4:5553", st_v4col["warnings"])

        # Real BusyBox sh + real BusyBox nslookup wire-level UDP DNS test on a custom non-53 port
        # (Ubuntu busybox sh uses SH_STANDALONE applets, so wire UDP exercises real busybox nslookup end-to-end)
        busybox_bin = shutil.which("busybox")
        if busybox_bin:
            import socket

            dns_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            dns_sock.bind(("127.0.0.1", 0))
            dns_port = dns_sock.getsockname()[1]
            dns_sock.settimeout(0.2)
            stop_dns = threading.Event()
            dns_reply_mode = {"kind": "nxdomain"}

            def serve_udp_dns() -> None:
                while not stop_dns.is_set():
                    try:
                        pkt, addr = dns_sock.recvfrom(512)
                    except socket.timeout:
                        continue
                    except OSError:
                        break
                    if len(pkt) < 12:
                        continue
                    txid = pkt[:2]
                    qsec = pkt[12:]
                    if dns_reply_mode["kind"] == "aaaa":
                        # Standard response, 1 AAAA answer pointing to compressed qname (0xc00c)
                        ans = b"\xc0\x0c\x00\x1c\x00\x01\x00\x00\x00\x3c\x00\x10" + socket.inet_pton(
                            socket.AF_INET6, "2606:4700:10::6814:179a"
                        )
                        resp = txid + b"\x81\x80\x00\x01\x00\x01\x00\x00\x00\x00" + qsec + ans
                    else:
                        resp = txid + b"\x81\x83\x00\x01\x00\x00\x00\x00\x00\x00" + qsec
                    dns_sock.sendto(resp, addr)

            dns_thread = threading.Thread(target=serve_udp_dns, daemon=True)
            dns_thread.start()
            try:
                self.write_uci_kv({
                    "ps5block.main.enabled": "1",
                    "ps5block.main.mode": "ip",
                    "ps5block.main.dns_block": "1",
                    "ps5block.main.force_dns": "1",
                    "ps5block.main.dns_strict": "0",
                    "ps5block.main.l3_block": "1",
                    "ps5block.main.blocklist": "updates",
                    "dhcp.lan.ra": "server",
                    "dhcp.lan.dhcpv6": "server",
                    "dhcp.cfg01411c": "dnsmasq",
                    "dhcp.cfg01411c.address": "/update.playstation.net/",
                    "dhcp.@dnsmasq[0].port": str(dns_port),
                })
                bb_env = os.environ.copy()
                bb_env.update(env)
                bb_env["PATH"] = f"{self.mock_bin}:{bb_env['PATH']}"
                bb_env["PS5BLOCK_STATE_DIR"] = str(self.state_dir)
                bb_env["QUIET"] = "1"

                bb_nx = subprocess.run(
                    [busybox_bin, "sh", str(PS5BLOCK_SCRIPT), "status-json"],
                    env=bb_env,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                bb_nx_st = json.loads(bb_nx.stdout)
                self.assertEqual(bb_nx_st["ipv6_check"]["main_dns_port"], dns_port)
                self.assertEqual(bb_nx_st["ipv6_check"]["aaaa_test"], "blocked")
                self.assertEqual(bb_nx_st["ipv6_check"]["overall"], "ok")

                dns_reply_mode["kind"] = "aaaa"
                bb_leak = subprocess.run(
                    [busybox_bin, "sh", str(PS5BLOCK_SCRIPT), "status-json"],
                    env=bb_env,
                    capture_output=True,
                    text=True,
                    check=True,
                )
                bb_leak_st = json.loads(bb_leak.stdout)
                self.assertEqual(bb_leak_st["ipv6_check"]["aaaa_test"], "resolves")
                self.assertEqual(bb_leak_st["ipv6_check"]["overall"], "bad")
            finally:
                stop_dns.set()
                dns_sock.close()
                dns_thread.join(timeout=2)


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

    def test_luci_live_status_monitoring_hooks(self) -> None:
        luci_src = LUCI_MAIN_JS.read_text(encoding="utf-8")
        for token in (
            "jb_state",
            "pldmgr_open",
            "elfldr_open",
            "ftp_open",
            "probed_at",
            "arp_online",
            "Jailbroken · Ready",
            "Online · Not jailbroken",
            "Open Payload Manager",
            "Refresh Status",
            "ipv6_check",
            "IPv6 Anti-Leak Self-Check",
            "openclash_dns_port_collision",
            "OpenClash IPv4 hijack → :%s (Collision!)",
            "ipv6_aaaa_not_blocked",
            "dns_hijack_v6_port",
            "aaaa_test",
            "dns_v6_packets",
            "l3_v6_count",
        ):
            self.assertIn(token, luci_src, f"LuCI main.js missing live status token {token!r}")

    def test_readme_excludes_non_openwrt_firmwares(self) -> None:
        zh = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        en = (REPO_ROOT / "README_EN.md").read_text(encoding="utf-8")
        self.assertIn("华硕梅林", zh)
        self.assertIn("Padavan", zh)
        self.assertIn("Asuswrt-Merlin", en)
        self.assertIn("Padavan", en)
        # v2.3.2 1-line SSH pre-check command present in both bilingual READMEs
        self.assertIn("/etc/openwrt_release", zh)
        self.assertIn("/etc/openwrt_release", en)
        self.assertIn("ps5block diag-report", zh)
        self.assertIn("ps5block diag-report", en)

    def test_luci_v232_diag_and_update_contracts(self) -> None:
        luci_src = LUCI_MAIN_JS.read_text(encoding="utf-8")
        rpcd_src = (REPO_ROOT / "src/usr/libexec/rpcd/ps5block").read_text(encoding="utf-8")
        acl_data = json.loads(
            (REPO_ROOT / "src/usr/share/rpcd/acl.d/luci-app-ps5block.json").read_text(encoding="utf-8")
        )
        read_methods = set(acl_data["luci-app-ps5block"]["read"]["ubus"]["ps5block"])
        write_methods = set(acl_data["luci-app-ps5block"]["write"]["ubus"]["ps5block"])
        self.assertTrue({"diag_report", "update_check", "update_status"}.issubset(read_methods))
        self.assertIn("update_start", write_methods)
        self.assertNotIn("update_start", read_methods)
        self.assertIn('"update_start": {}', rpcd_src)
        self.assertIn("/usr/sbin/ps5block update-start || true", rpcd_src)

        for token in (
            "method: 'diag_report'",
            "method: 'update_check'",
            "method: 'update_start', expect:",
            "method: 'update_status'",
            "copyTextCompat",
            "execCommand('copy')",
            "Download .txt",
            "Export Sanitized Diagnostics",
            "update_auto_check",
            "update_mirror_prefix",
            "updateDisconnects <= 10",
            "Reload Page",
        ):
            self.assertIn(token, luci_src, f"LuCI main.js missing v2.3.2 token {token!r}")

    def test_luci_v233_redesigned_diag_and_lan_only_contracts(self) -> None:
        luci_src = LUCI_MAIN_JS.read_text(encoding="utf-8")
        rpcd_src = (REPO_ROOT / "src/usr/libexec/rpcd/ps5block").read_text(encoding="utf-8")
        acl_data = json.loads(
            (REPO_ROOT / "src/usr/share/rpcd/acl.d/luci-app-ps5block.json").read_text(encoding="utf-8")
        )
        read_methods = set(acl_data["luci-app-ps5block"]["read"]["ubus"]["ps5block"])
        write_methods = set(acl_data["luci-app-ps5block"]["write"]["ubus"]["ps5block"])
        self.assertIn("lan_only", write_methods)
        self.assertNotIn("lan_only", read_methods)
        self.assertIn('"lan_only": { "enabled": true }', rpcd_src)

        for token in (
            "method: 'lan_only'",
            ".ps5jb-diag-table",
            "text-align: left !important",
            ".ps5jb-code-wrap",
            ".ps5jb-domain-list",
            "Main dnsmasq zero-pollution",
            "Update-only CDN",
            "Pure LAN mode (cut PS5 internet)",
            "3-layer orthogonal · zero non-PS5 impact",
        ):
            self.assertIn(token, luci_src, f"LuCI main.js missing v2.3.3 token {token!r}")

    def test_luci_v235_five_tab_ia_and_lmo_trimws_coverage(self) -> None:
        import importlib.util
        import struct

        luci_src = LUCI_MAIN_JS.read_text(encoding="utf-8")

        # 5-tab SSR Plus+-inspired IA & strict section separation
        for token in (
            "[ 'overview', _('Console Overview') ]",
            "[ 'payload', _('Payloads & Tools') ]",
            "[ 'settings', _('Basic Settings') ]",
            "[ 'status', _('Status & Diagnostics') ]",
            "[ 'update', _('Software Update') ]",
            "groupPhysicalConsoles",
            "consoleGroupAction",
            "syncPageFooter",
            "renderUpdatePrefsCard",
            "saveUpdatePrefs",
            "self.switchTab('update')",
            "'data-pane': 'update'",
        ):
            self.assertIn(token, luci_src, f"LuCI main.js missing v2.3.5 IA token {token!r}")

        # Software Update must NEVER be embedded inside renderStatusLive, and IPv6 self-check lives in Status, not Overview
        ov_start = luci_src.index("renderOverviewLive: function(st)")
        pl_start = luci_src.index("renderPayloadLive: function(st)")
        st_start = luci_src.index("renderStatusLive: function(st)")
        up_start = luci_src.index("updateStatus: function(forceRefresh)")
        overview_body = luci_src[ov_start:pl_start]
        status_body = luci_src[st_start:up_start]
        self.assertNotIn("_('IPv6 Anti-Leak Self-Check')", overview_body)
        self.assertIn("_('IPv6 Anti-Leak Self-Check')", status_body)
        self.assertNotIn("ps5jb-update-card", status_body)
        self.assertNotIn("renderUpdateCard(", status_body)

        # Verify every _() key has zero leading/trailing whitespace and resolves via LuCI cbi.js trimws() + sfh_hash()
        spec = importlib.util.spec_from_file_location("build_lmo_mod", REPO_ROOT / "tools/build_lmo.py")
        assert spec and spec.loader
        bl_src = (REPO_ROOT / "tools/build_lmo.py").read_text(encoding="utf-8")
        bl_ns: dict[str, object] = {}
        exec(bl_src.split("base = os.path.dirname")[0], bl_ns)
        sfh_hash = bl_ns["sfh_hash"]
        luci_trimws = bl_ns["luci_trimws"]
        assert callable(sfh_hash) and callable(luci_trimws)

        lmo_blob = (REPO_ROOT / "src/usr/lib/lua/luci/i18n/ps5block.zh-cn.lmo").read_bytes()
        idx_off = struct.unpack(">I", lmo_blob[-4:])[0]
        count = (len(lmo_blob) - 4 - idx_off) // 16
        lmo_map: dict[tuple[int, int], str] = {}
        for i in range(count):
            kh, vh, off, ln = struct.unpack(">IIII", lmo_blob[idx_off + i * 16 : idx_off + (i + 1) * 16])
            lmo_map[(kh, vh)] = lmo_blob[off : off + ln].decode("utf-8")

        keys: list[str] = []
        for m in re.finditer(r"_\('((?:\\.|[^'\\])*)'\)", luci_src):
            s = m.group(1).replace("\\'", "'").replace("\\\\", "\\")
            if s not in keys:
                keys.append(s)
        for m in re.finditer(r'_\("((?:\\.|[^"\\])*)"\)', luci_src):
            s = m.group(1).replace('\\"', '"').replace("\\\\", "\\")
            if s not in keys:
                keys.append(s)

        ws_bad = [k for k in keys if k != luci_trimws(k)]
        self.assertEqual(ws_bad, [], f"Found _() keys with untrimmed whitespace: {ws_bad}")

        missing = [k for k in keys if (sfh_hash(luci_trimws(k).encode("utf-8")), 1) not in lmo_map]
        self.assertEqual(missing, [], f"Untranslated _() keys after LuCI trimws(): {missing}")

        expected_zh = {
            "Console Overview": "主机概览",
            "Payloads & Tools": "载荷工具",
            "Basic Settings": "基本设置",
            "Status & Diagnostics": "运行状态",
            "Software Update": "软件更新",
            "On your PS5:": "PS5 操作：",
            "Installed:": "当前版本：",
            "Package tier:": "已装档位：",
            "Package manager:": "包管理器：",
            "Latest release:": "最新正式版：",
            "Matched package:": "匹配安装包：",
            "IP:": "IP：",
            "Folder:": "目录：",
            "Payload folder:": "载荷目录：",
        }
        for en_key, zh_val in expected_zh.items():
            resolved = lmo_map.get((sfh_hash(luci_trimws(en_key).encode("utf-8")), 1))
            self.assertEqual(resolved, zh_val, f"LMO lookup mismatch for {en_key!r}: {resolved!r}")

    def test_jb_host_index_center_stage_and_mismatch_guard(self) -> None:
        html = INDEX_HTML.read_text(encoding="utf-8")
        for token in (
            'id="primary-stage"',
            'class="primary-stage"',
            "placePrimaryTile",
            "armMismatchTile",
            "data-mismatch-armed",
            "mismatchDesc",
            "mismatchAct",
        ):
            self.assertIn(token, html, f"index.html missing center-stage / mismatch-guard token {token!r}")

    def test_check_upstream_stale_detection_and_build_release_gate(self) -> None:
        import contextlib
        import importlib.util
        import io
        from datetime import datetime, timezone
        from unittest import mock

        spec = importlib.util.spec_from_file_location("check_upstream_mod", REPO_ROOT / "tools/check_upstream.py")
        assert spec and spec.loader
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        # Threshold resolution: defaults, manifest opt-out (0), and CLI override
        self.assertEqual(mod.resolve_stale_threshold_days({"track": "commit"}), 60)
        self.assertEqual(mod.resolve_stale_threshold_days({"track": "release"}), 180)
        self.assertEqual(mod.resolve_stale_threshold_days({"track": "commit", "stale_after_days": 0}, override_days=30), 0)
        self.assertEqual(mod.resolve_stale_threshold_days({"track": "commit"}, override_days=45), 45)

        ref_now = datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc)
        stale_comp = {
            "id": "relapse",
            "label": "Relapse",
            "repo": "example/relapse",
            "branch": "main",
            "track": "commit",
            "pinned_commit": "abc1234",
        }
        fresh_comp = {
            "id": "elnino",
            "label": "ElNino",
            "repo": "example/elnino",
            "branch": "main",
            "track": "commit",
            "pinned_commit": "def5678",
        }

        def fake_fetch_github(url: str, token: str = "") -> list[dict[str, object]]:
            if "example/relapse" in url:
                return [{
                    "sha": "abc1234",
                    "commit": {"message": "old commit", "committer": {"date": "2026-10-01T00:00:00Z"}},
                }]
            return [{
                "sha": "def5678",
                "commit": {"message": "fresh commit", "committer": {"date": "2026-12-20T00:00:00Z"}},
            }]

        with mock.patch.object(mod, "fetch_github_api", side_effect=fake_fetch_github):
            r_stale = mod.inspect_upstream_component(stale_comp, "", reference_time=ref_now)
            self.assertFalse(r_stale["drifted"])
            self.assertTrue(r_stale["stale"])
            self.assertEqual(r_stale["age_days"], 88)

            r_fresh = mod.inspect_upstream_component(fresh_comp, "", reference_time=ref_now)
            self.assertFalse(r_fresh["drifted"])
            self.assertFalse(r_fresh["stale"])
            self.assertEqual(r_fresh["age_days"], 8)

            stale_buf = io.StringIO()
            with (
                mock.patch.object(mod, "verify_local_bundle", return_value=[]),
                mock.patch.object(mod, "load_manifest", return_value={"components": [stale_comp]}),
            ):
                with contextlib.redirect_stdout(stale_buf):
                    rc_stale = mod.cmd_check(as_json=True, stale_days_override=60, reference_time=ref_now)
            self.assertEqual(rc_stale, 2)
            stale_payload = json.loads(stale_buf.getvalue())
            self.assertTrue(stale_payload["has_stale"])
            self.assertFalse(stale_payload["has_drift"])
            self.assertEqual([c["id"] for c in stale_payload["stale_components"]], ["relapse"])

            fresh_buf = io.StringIO()
            with (
                mock.patch.object(mod, "verify_local_bundle", return_value=[]),
                mock.patch.object(mod, "load_manifest", return_value={"components": [fresh_comp]}),
            ):
                with contextlib.redirect_stdout(fresh_buf):
                    rc_fresh = mod.cmd_check(as_json=True, stale_days_override=60, reference_time=ref_now)
            self.assertEqual(rc_fresh, 0)
            fresh_payload = json.loads(fresh_buf.getvalue())
            self.assertFalse(fresh_payload["has_stale"])
            self.assertFalse(fresh_payload["has_drift"])

        # build_release.py must always verify manifest and expose --check-upstreams gate
        br_src = (REPO_ROOT / "tools/build_release.py").read_text(encoding="utf-8")
        self.assertIn("--check-upstreams", br_src)
        self.assertIn('tools/check_upstream.py"), "verify"', br_src)
        self.assertIn('tools/check_upstream.py"), "check"', br_src)


class TestDiagReportAndSelfUpdate(unittest.TestCase):
    """v2.3.2 tests for sanitized diag-report export, release-manifest.json, and detached background upgrade."""

    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory(prefix="ps5jb-v232-test-")
        self.base = Path(self.tmpdir.name)
        self.mock_bin = self.base / "bin"
        self.state_dir = self.base / "state"
        self.tmp_dir = self.base / "tmp"
        self.overlay_dir = self.base / "overlay"
        self.lock_dir = self.base / "lock/ps5block-update.lock"
        self.jb_default_root = self.base / "jb-default-www"
        self.uci_file = self.base / "uci.kv"
        self.mock_bin.mkdir()
        self.state_dir.mkdir()
        self.tmp_dir.mkdir()
        self.overlay_dir.mkdir()
        self.jb_default_root.mkdir()
        (self.jb_default_root / "index.html").write_text("<html>std</html>", encoding="utf-8")
        self.uci_file.write_text("", encoding="utf-8")

        # Faithful multiline-safe jshn.sh shim (mirrors OpenWrt libubox jshn -w escaping)
        self.jshn_shim = self.base / "jshn-v232.sh"
        self.jshn_shim.write_text(
            "#!/bin/sh\n"
            "JSHN_PY='import base64, json, sys\n"
            "root = {}; stack = [root]\n"
            "for line in sys.stdin.read().splitlines():\n"
            "    if not line: continue\n"
            "    parts = line.split(\"\\t\", 2)\n"
            "    kind = parts[0]\n"
            "    if kind == \"obj\":\n"
            "        node = {}; cur = stack[-1]\n"
            "        (cur.append(node) if isinstance(cur, list) else cur.__setitem__(parts[1], node))\n"
            "        stack.append(node)\n"
            "    elif kind == \"arr\":\n"
            "        node = []; cur = stack[-1]\n"
            "        (cur.append(node) if isinstance(cur, list) else cur.__setitem__(parts[1], node))\n"
            "        stack.append(node)\n"
            "    elif kind == \"pop\":\n"
            "        stack.pop()\n"
            "    else:\n"
            "        k = parts[1]; raw = base64.b64decode(parts[2]).decode(\"utf-8\", \"replace\") if len(parts) > 2 else \"\"\n"
            "        if kind == \"int\": val = int(raw) if raw.lstrip(\"-\").isdigit() else 0\n"
            "        elif kind == \"bool\": val = (raw in (\"1\", \"true\"))\n"
            "        else: val = raw\n"
            "        cur = stack[-1]\n"
            "        (cur.append(val) if isinstance(cur, list) else cur.__setitem__(k, val))\n"
            "print(json.dumps(root))'\n"
            "_jshn_b64() { printf '%s' \"$1\" | base64 | tr -d '\\n'; }\n"
            "json_init() { JSHN_LOG=\"$PS5BLOCK_STATE_DIR/.jshn-v232-$$.log\"; : > \"$JSHN_LOG\"; }\n"
            "json_add_string() { printf 'str\\t%s\\t%s\\n' \"$1\" \"$(_jshn_b64 \"$2\")\" >> \"$JSHN_LOG\"; }\n"
            "json_add_int() { printf 'int\\t%s\\t%s\\n' \"$1\" \"$(_jshn_b64 \"$2\")\" >> \"$JSHN_LOG\"; }\n"
            "json_add_boolean() { printf 'bool\\t%s\\t%s\\n' \"$1\" \"$(_jshn_b64 \"$2\")\" >> \"$JSHN_LOG\"; }\n"
            "json_add_object() { printf 'obj\\t%s\\n' \"$1\" >> \"$JSHN_LOG\"; }\n"
            "json_close_object() { printf 'pop\\n' >> \"$JSHN_LOG\"; }\n"
            "json_add_array() { printf 'arr\\t%s\\n' \"$1\" >> \"$JSHN_LOG\"; }\n"
            "json_close_array() { printf 'pop\\n' >> \"$JSHN_LOG\"; }\n"
            "json_dump() { python3 -c \"$JSHN_PY\" < \"$JSHN_LOG\"; rm -f \"$JSHN_LOG\"; }\n",
            encoding="utf-8",
        )

        # Faithful OpenWrt jsonfilter shim supporting -i <file> / stdin, -q, -e '@.a.b' and '@.arr[*]'
        self.write_mock_bin(
            "jsonfilter",
            "#!/usr/bin/env python3\n"
            "import json, re, sys\n"
            "args = sys.argv[1:]\n"
            "in_file = None; expr = None; i = 0\n"
            "while i < len(args):\n"
            "    if args[i] == '-i': in_file = args[i+1]; i += 2\n"
            "    elif args[i] == '-e': expr = args[i+1]; i += 2\n"
            "    elif args[i] == '-q': i += 1\n"
            "    else: i += 1\n"
            "try:\n"
            "    raw = open(in_file, encoding='utf-8').read() if in_file else sys.stdin.read()\n"
            "    data = json.loads(raw)\n"
            "except Exception:\n"
            "    sys.exit(1)\n"
            "if not expr or not expr.startswith('@'): sys.exit(1)\n"
            "tokens = re.findall(r'\\.([A-Za-z0-9_]+)|\\[(\\d+|\\*|\"[^\"]+\")\\]', expr[1:])\n"
            "cur = [data]\n"
            "for dot_k, br_k in tokens:\n"
            "    nxt = []\n"
            "    for item in cur:\n"
            "        if dot_k:\n"
            "            if isinstance(item, dict) and dot_k in item: nxt.append(item[dot_k])\n"
            "        elif br_k == '*':\n"
            "            if isinstance(item, list): nxt.extend(item)\n"
            "        elif br_k.isdigit():\n"
            "            idx = int(br_k)\n"
            "            if isinstance(item, list) and idx < len(item): nxt.append(item[idx])\n"
            "        else:\n"
            "            k = br_k.strip('\"')\n"
            "            if isinstance(item, dict) and k in item: nxt.append(item[k])\n"
            "    cur = nxt\n"
            "if not cur: sys.exit(1)\n"
            "for v in cur:\n"
            "    if isinstance(v, bool): print('true' if v else 'false')\n"
            "    elif isinstance(v, (dict, list)): print(json.dumps(v))\n"
            "    elif v is None: pass\n"
            "    else: print(v)\n",
        )

        # Mock uci backed by self.uci_file (supports get, set, delete, show)
        self.write_mock_bin(
            "uci",
            "#!/usr/bin/env python3\n"
            "import sys\n"
            f"path = {str(self.uci_file)!r}\n"
            "args = sys.argv[1:]\n"
            "if args and args[0] == '-q': args = args[1:]\n"
            "if not args: sys.exit(0)\n"
            "cmd = args[0]\n"
            "try:\n"
            "    lines = open(path, encoding='utf-8').read().splitlines()\n"
            "except FileNotFoundError:\n"
            "    lines = []\n"
            "entries = []\n"
            "for ln in lines:\n"
            "    if '|' in ln:\n"
            "        k, v = ln.split('|', 1)\n"
            "        entries.append([k, v])\n"
            "if cmd == 'get' and len(args) >= 2:\n"
            "    key = args[1]\n"
            "    for k, v in entries:\n"
            "        if k == key:\n"
            "            print(v)\n"
            "            sys.exit(0)\n"
            "    sys.exit(1)\n"
            "elif cmd == 'set' and len(args) >= 2 and '=' in args[1]:\n"
            "    key, val = args[1].split('=', 1)\n"
            "    updated = False\n"
            "    for item in entries:\n"
            "        if item[0] == key:\n"
            "            item[1] = val\n"
            "            updated = True\n"
            "            break\n"
            "    if not updated:\n"
            "        entries.append([key, val])\n"
            "    with open(path, 'w', encoding='utf-8') as f:\n"
            "        for k, v in entries:\n"
            "            f.write(f'{k}|{v}\\n')\n"
            "    sys.exit(0)\n"
            "elif cmd == 'delete' and len(args) >= 2:\n"
            "    key = args[1]\n"
            "    entries = [item for item in entries if item[0] != key]\n"
            "    with open(path, 'w', encoding='utf-8') as f:\n"
            "        for k, v in entries:\n"
            "            f.write(f'{k}|{v}\\n')\n"
            "    sys.exit(0)\n"
            "elif cmd == 'show' and len(args) >= 2 and args[1] == 'dhcp':\n"
            "    for k, v in entries:\n"
            "        if k.startswith('dhcp.'):\n"
            "            print(f'{k}={v}')\n"
            "    sys.exit(0)\n"
            "sys.exit(0)\n",
        )
        self.write_mock_bin("logger", "#!/bin/sh\nexit 0\n")
        self.write_mock_bin("ubus", "#!/bin/sh\nexit 1\n")

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def write_mock_bin(self, name: str, script: str) -> Path:
        p = self.mock_bin / name
        p.write_text(script, encoding="utf-8")
        p.chmod(p.stat().st_mode | stat.S_IXUSR)
        return p

    def write_uci_kv(self, entries: dict[str, str]) -> None:
        self.uci_file.write_text(
            "".join(f"{k}|{v}\n" for k, v in entries.items()),
            encoding="utf-8",
        )

    def base_env(self, extra: dict[str, str] | None = None, path_override: str | None = None) -> dict[str, str]:
        env = os.environ.copy()
        env["PATH"] = path_override if path_override is not None else f"{self.mock_bin}:{env['PATH']}"
        env["PS5BLOCK_STATE_DIR"] = str(self.state_dir)
        env["PS5BLOCK_JSHN"] = str(self.jshn_shim)
        env["PS5BLOCK_TMP_DIR"] = str(self.tmp_dir)
        env["PS5BLOCK_OVERLAY_DIR"] = str(self.overlay_dir)
        env["PS5BLOCK_UPDATE_LOCK"] = str(self.lock_dir)
        env["PS5BLOCK_UPDATE_CACHE"] = str(self.tmp_dir / "ps5block-update-cache.json")
        env["PS5BLOCK_JB_DEFAULT_ROOT"] = str(self.jb_default_root)
        env["PS5BLOCK_SHARE"] = str(REPO_ROOT / "src/usr/share/ps5block")
        env["PS5BLOCK_CRON_FILE"] = str(self.base / "crontabs" / "root")
        env["PS5BLOCK_CRON_INIT"] = str(self.base / "no-cron-init")
        env["PS5BLOCK_DNSMASQ_INIT"] = str(self.base / "no-dnsmasq-init")
        env["PS5BLOCK_DNS_STATE"] = str(self.base / "ps5block.dns")
        env["PS5BLOCK_FW4_PERSIST"] = str(self.base / "ruleset-post" / "98-ps5block.nft")
        env["PS5BLOCK_ECM_DEFUNCT"] = str(self.base / "no-ecm-defunct")
        env["PS5BLOCK_NO_SYSLOG"] = "1"
        env["PS5BLOCK_SKIP_PROBE"] = "1"
        env["QUIET"] = "1"
        if extra:
            env.update(extra)
        return env

    def run_ps5block(self, *args: str, extra_env: dict[str, str] | None = None, path_override: str | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["/bin/sh", str(PS5BLOCK_SCRIPT), *args],
            env=self.base_env(extra_env, path_override=path_override),
            capture_output=True,
            text=True,
        )

    def test_diag_report_completeness_and_strict_sanitization(self) -> None:
        rel_file = self.base / "openwrt_release"
        rel_file.write_text(
            "DISTRIB_ID='QWRT'\n"
            "DISTRIB_RELEASE='25.12.2'\n"
            "DISTRIB_TARGET='ipq53xx/generic'\n"
            "DISTRIB_DESCRIPTION='QWRT 25.12.2 R26.10.3'\n",
            encoding="utf-8",
        )
        model_file = self.base / "model"
        model_file.write_text("JDCloud BE6500\n", encoding="utf-8")

        arp_file = self.base / "arp"
        arp_file.write_text(
            "IP address HW type Flags HW address Mask Device\n"
            "192.168.3.110 0x1 0x2 B4:1F:4D:AA:BB:CC * br-lan\n"
            "192.168.3.99 0x1 0x2 11:22:33:44:55:66 * br-lan\n",
            encoding="utf-8",
        )
        leases_file = self.base / "leases"
        leases_file.write_text(
            "1798490000 b4:1f:4d:aa:bb:cc 192.168.3.110 PS5-LivingRoom *\n"
            "1798490000 11:22:33:44:55:66 192.168.3.99 my-secret-laptop *\n",
            encoding="utf-8",
        )
        oc_conf = self.base / "openclash"
        oc_conf.write_text("# mock\n", encoding="utf-8")

        self.write_mock_bin("fw4", "#!/bin/sh\nexit 0\n")
        self.write_mock_bin("uhttpd", "#!/bin/sh\nexit 0\n")
        self.write_mock_bin(
            "opkg",
            "#!/bin/sh\n"
            'if [ "$1" = "status" ] && [ "$2" = "luci-app-ps5block" ]; then\n'
            '  printf "Package: luci-app-ps5block\\nStatus: install user installed\\n"\n'
            "  exit 0\n"
            'elif [ "$1" = "list-installed" ]; then\n'
            '  printf "libustream-openssl20201210 - 2024-07-28\\n"\n'
            "  exit 0\n"
            "fi\n"
            "exit 1\n",
        )
        self.write_mock_bin(
            "dnsmasq",
            "#!/bin/sh\n"
            'if [ "$1" = "--version" ]; then echo "Dnsmasq version 2.93  Copyright"; exit 0; fi\n'
            "exit 0\n",
        )
        self.write_mock_bin(
            "pidof",
            "#!/bin/sh\n"
            'if [ "$1" = "clash_meta" ]; then echo 4242; exit 0; fi\n'
            "exit 1\n",
        )
        self.write_mock_bin(
            "nft",
            "#!/bin/sh\n"
            'case "$*" in\n'
            '  "--version") echo "nftables v1.0.8 (Old Doc Yak #2)" ;;\n'
            '  "list tables") printf "table inet fw4\\ntable inet ps5block\\n" ;;\n'
            '  "list chain inet fw4 dstnat")\n'
            '    printf "chain dstnat {\\n  meta nfproto ipv4 udp dport 53 counter packets 20 bytes 1600 redirect to :53 comment \\"OpenClash DNS Hijack\\"\\n  ip6 nexthdr udp udp dport 53 counter packets 10 bytes 800 redirect to :53 comment \\"OpenClash DNS Hijack\\"\\n}\\n" ;;\n'
            '  "list table inet ps5block")\n'
            '    printf "table inet ps5block {\\n  set lan_if {\\n    type ifname\\n    elements = { \\"br-lan\\" }\\n  }\\n  chain dns_redirect {\\n    iifname @lan_if meta nfproto ipv4 ip saddr @console_ips meta l4proto { tcp, udp } th dport 53 counter packets 12 bytes 960 redirect to :5553 comment \\"force_dns\\"\\n    iifname @lan_if meta nfproto ipv6 meta l4proto { tcp, udp } th dport 53 fib daddr type != local counter packets 7 bytes 560 redirect to :53 comment \\"force_dns_v6_lan\\"\\n  }\\n  chain block {\\n    iifname @lan_if ip daddr @upd4 counter packets 3 bytes 180 drop comment \\"l3_v4\\"\\n    iifname @lan_if ip6 daddr @upd6 counter packets 4 bytes 320 drop comment \\"l3_v6_lan\\"\\n  }\\n  chain forward_guard {\\n    iifname @lan_if meta nfproto ipv6 meta l4proto { tcp, udp } th dport 53 counter packets 0 bytes 0 drop comment \\"force_dns_v6_lan_leak\\"\\n  }\\n}\\n" ;;\n'
            '  "list set inet ps5block upd6") printf "set upd6 {\\n  elements = { 2600:1408::1, 2600:1408::2 }\\n}\\n" ;;\n'
            '  "list set inet ps5block upd4") printf "set upd4 {\\n  elements = { 203.0.113.9, 198.51.100.7 }\\n}\\n" ;;\n'
            '  "list set inet ps5block doh4"|"list set inet ps5block doh6") printf "set d {\\n  elements = { 1.1.1.1 }\\n}\\n" ;;\n'
            '  "list set inet ps5block console_ips") printf "set c {\\n  elements = { 192.168.3.110 }\\n}\\n" ;;\n'
            '  "list set inet ps5block lan_if") printf "set l {\\n  elements = { br-lan }\\n}\\n" ;;\n'
            "  *) exit 1 ;;\n"
            "esac\n",
        )
        self.write_mock_bin(
            "nslookup",
            "#!/bin/sh\n"
            'if [ "$1" = "--help" ]; then printf "BusyBox v1.33.2\\nUsage: nslookup HOST [SERVER]\\n"; exit 0; fi\n'
            'printf "Server:\\t127.0.0.1\\nAddress:\\t127.0.0.1:53\\n\\n** server can\\047t find dus01.ps5.update.playstation.net: NXDOMAIN\\n"\n'
            "exit 1\n",
        )
        self.write_mock_bin(
            "ss",
            "#!/bin/sh\n"
            'for n in 1 2 3 4 5 6 7 8 9 10 11 12; do\n'
            '  printf "tcp LISTEN 0 32 [240e:390:abcd:%04x::1]:53 [::]:* users:((\\"dnsmasq\\",pid=100,fd=6))\\n" "$n"\n'
            "done\n"
            'printf "udp UNCONN 0 0 0.0.0.0:53 0.0.0.0:* users:((\\"dnsmasq\\",pid=100,fd=5))\\n"\n'
            'printf "tcp LISTEN 0 32 192.168.3.1:5553 0.0.0.0:* users:((\\"dnsmasq\\",pid=200,fd=4))\\n"\n'
            'printf "udp UNCONN 0 0 192.168.3.1:5553 0.0.0.0:* users:((\\"dnsmasq\\",pid=200,fd=5))\\n"\n'
            'printf "tcp LISTEN 0 32 203.0.113.45:53 0.0.0.0:* users:((\\"dnsmasq\\",pid=100,fd=7))\\n"\n',
        )
        self.write_mock_bin(
            "logread",
            "#!/bin/sh\n"
            'printf "Mon Dec 28 14:25:03 2026 user.notice ps5block: wan=203.0.113.45/24 cgnat=100.64.12.34 dns=1.1.1.1\\n"\n'
            'printf "Mon Dec 28 14:25:04 2026 user.notice ps5block: v6=240e:390:abcd:1234::1/60 full=2001:0db8:aa:bb:cc:dd:ee:ff\\n"\n'
            'printf "Mon Dec 28 14:25:05 2026 user.notice ps5block: console=B4:1F:4D:AA:BB:CC lan=192.168.3.110 local6=fe80::1 ula=fd12:3456::1 fw=14.00.00.39\\n"\n',
        )

        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "ip",
            "ps5block.main.dns_block": "1",
            "ps5block.main.force_dns": "1",
            "ps5block.main.l3_block": "1",
            "ps5block.main.blocklist": "updates",
            "ps5block.main.jb_host_enabled": "1",
            "dhcp.@dnsmasq[0].port": "53",
            "dhcp.lan.ra": "server",
            "dhcp.lan.dhcpv6": "server",
            "dhcp.cfg01411c": "dnsmasq",
            "dhcp.cfg01411c.address": "/update.playstation.net/",
            "firewall.@defaults[0].flow_offloading": "0",
            "openclash.config.en_mode": "redir-host",
            "openclash.config.proxy_mode": "rule",
            "openclash.config.enable_redirect_dns": "1",
            "openclash.config.ipv6_enable": "1",
            "openclash.config.dns_port": "7874",
        })

        extra = {
            "PS5BLOCK_OPENWRT_RELEASE": str(rel_file),
            "PS5BLOCK_SYSINFO_MODEL": str(model_file),
            "PS5BLOCK_ARP": str(arp_file),
            "PS5BLOCK_LEASES": str(leases_file),
            "PS5BLOCK_CONNTRACK": str(self.base / "no-conntrack"),
            "PS5BLOCK_OC_CONF": str(oc_conf),
        }

        proc_json = self.run_ps5block("diag-report-json", extra_env=extra)
        self.assertEqual(proc_json.returncode, 0, proc_json.stderr)
        payload = json.loads(proc_json.stdout)
        self.assertEqual(payload["result"], 0)
        self.assertEqual(payload["tier"], "standard")
        self.assertEqual(payload["pkg_manager"], "opkg")
        report = payload["report"]
        line_count = len(report.splitlines())
        self.assertGreaterEqual(line_count, 25)
        self.assertLessEqual(line_count, 65)

        # Required sections & key telemetry present
        for must_have in (
            "## 1. System & Storage",
            "## 2. Core Dependencies & Tool Variants",
            "## 3. DNS / Network / Coexisting Plugins (No Secrets)",
            "## 4. ps5block Runtime, IPv6 Check & Recent Logs",
            "QWRT 25.12.2 R26.10.3",
            "JDCloud BE6500",
            "libustream-openssl",
            "nslookup=busybox(-p)",
            "OpenClash: running(",
            "PassWall=",
            "AdGuardHome=",
            "SmartDNS=",
            "MosDNS=",
            "b4:1f:4d:xx:xx:xx",
            "192.168.3.110",
            "tcp 192.168.3.1:5553 (dnsmasq)",
            "udp 192.168.3.1:5553 (dnsmasq)",
            "lan_if=br-lan",
            "nft chain dns_redirect: force_dns(12) force_dns_v6_lan(7)",
            "nft chain block: l3_v4(3) l3_v6_lan(4)",
            "nft chain forward_guard: force_dns_v6_lan_leak(0)",
            "fe80::1",
            "fd12:3456::1",
            "14:25:03",
            "14.00.00.39",
            "<PUBLIC_V4>",
            "<PUBLIC_V6>",
        ):
            self.assertIn(must_have, report, f"Missing expected content in diag-report: {must_have!r}")

        self.assertNotIn("lan_if=0", report)
        # 12 duplicate public IPv6 :53 listeners must deduplicate to a single line and NEVER truncate :5553
        self.assertEqual(report.count("tcp [<PUBLIC_V6>]:53 (dnsmasq)"), 1)
        self.assertLess(report.index("192.168.3.1:5553"), report.index("0.0.0.0:53"))
        self.assertNotIn("awk:", proc_json.stderr)

        # Strict privacy: ZERO public IPs, full MACs, or non-PS5 DHCP clients leaked
        for forbidden in (
            "203.0.113.45",
            "100.64.12.34",
            "1.1.1.1",
            "240e:390",
            "2001:0db8",
            "2600:1408",
            "AA:BB:CC",
            "aa:bb:cc",
            "44:55:66",
            "my-secret-laptop",
            "192.168.3.99",
        ):
            self.assertNotIn(forbidden, report, f"Sensitive token leaked in diag-report: {forbidden!r}")

        # BusyBox sh + BusyBox awk parity check (matches QWRT / OpenWrt runtime)
        busybox_bin = shutil.which("busybox")
        if busybox_bin:
            bb_dir = self.base / "bb-diag-bin"
            bb_dir.mkdir(exist_ok=True)
            bb_awk = bb_dir / "awk"
            bb_awk.write_text(f"#!/bin/sh\nexec {busybox_bin} awk \"$@\"\n", encoding="utf-8")
            bb_awk.chmod(bb_awk.stat().st_mode | stat.S_IXUSR)
            env_bb = self.base_env(
                extra=extra,
                path_override=f"{self.mock_bin}:{bb_dir}:{os.environ.get('PATH', '')}",
            )
            bb_proc = subprocess.run(
                [busybox_bin, "sh", str(PS5BLOCK_SCRIPT), "diag-report-json"],
                env=env_bb,
                capture_output=True,
                text=True,
            )
            self.assertEqual(bb_proc.returncode, 0, bb_proc.stderr)
            self.assertNotIn("awk:", bb_proc.stderr)
            bb_report = json.loads(bb_proc.stdout)["report"]
            self.assertIn("<PUBLIC_V4>", bb_report)
            self.assertIn("<PUBLIC_V6>", bb_report)
            self.assertIn("lan_if=br-lan", bb_report)
            self.assertIn("nft chain dns_redirect: force_dns(12) force_dns_v6_lan(7)", bb_report)
            self.assertIn("udp 192.168.3.1:5553 (dnsmasq)", bb_report)
            self.assertIn("b4:1f:4d:xx:xx:xx", bb_report)
            for forbidden in ("203.0.113.45", "100.64.12.34", "240e:390", "2001:0db8", "AA:BB:CC", "44:55:66", "my-secret-laptop"):
                self.assertNotIn(forbidden, bb_report, f"BusyBox awk leaked sensitive token: {forbidden!r}")

    def test_release_manifest_generation_and_schema(self) -> None:
        out_dir = self.base / "dist-manifest-test"
        subprocess.run(
            ["python3", str(REPO_ROOT / "tools/build_release.py"), "--skip-apk", "--out-dir", str(out_dir)],
            check=True,
            capture_output=True,
            text=True,
        )
        mf_path = out_dir / "release-manifest.json"
        self.assertTrue(mf_path.is_file())
        mf = json.loads(mf_path.read_text(encoding="utf-8"))
        self.assertEqual(mf["schema"], 1)
        self.assertTrue(mf["version"])
        self.assertTrue(mf["notes_zh"])
        self.assertTrue(mf["notes_en"])
        for key, pattern in (("standard_ipk", "luci-app-ps5block_"), ("core_ipk", "luci-app-ps5block-core_")):
            entry = mf["packages"][key]
            self.assertTrue(entry["filename"].startswith(pattern))
            pkg_file = out_dir / entry["filename"]
            self.assertTrue(pkg_file.is_file())
            self.assertEqual(entry["size"], pkg_file.stat().st_size)
            import hashlib
            self.assertEqual(entry["sha256"], hashlib.sha256(pkg_file.read_bytes()).hexdigest())
            self.assertTrue(entry["github_url"].startswith("https://github.com/sumuen/qwrt-ps5-jailbreak/releases/download/"))

    def test_update_check_and_detached_upgrade_security_and_fallbacks(self) -> None:
        import hashlib
        import time

        pkg_std_ipk = b"FAKE-STD-IPK-PAYLOAD-2.5.0" * 64
        pkg_core_ipk = b"FAKE-CORE-IPK-PAYLOAD-2.5.0" * 8
        pkg_std_apk = b"FAKE-STD-APK-PAYLOAD-2.5.0" * 64
        pkg_core_apk = b"FAKE-CORE-APK-PAYLOAD-2.5.0" * 8

        state_srv = {
            "manifest_hits": 0,
            "pkg_hits": 0,
            "mirror_hits": 0,
            "tamper_sha": False,
            "evil_url_mode": "",
        }

        class MockReleaseHandler(BaseHTTPRequestHandler):
            def log_message(self, fmt: str, *args: object) -> None:
                return

            def do_GET(self) -> None:
                base_url = f"http://127.0.0.1:{self.server.server_port}"
                dl_prefix = f"{base_url}/releases/download/v2.5.0/"
                core_ipk_url = f"{dl_prefix}luci-app-ps5block-core_2.5.0-r1_all.ipk"
                if state_srv["evil_url_mode"] == "origin":
                    core_ipk_url = "https://evil.invalid/download/v2.5.0/luci-app-ps5block-core_2.5.0-r1_all.ipk"
                elif state_srv["evil_url_mode"] == "traversal":
                    core_ipk_url = f"{base_url}/releases/download/v2.5.0/../../../../evil/repo/releases/download/v1/backdoor.ipk"
                elif state_srv["evil_url_mode"] == "filename_mismatch":
                    core_ipk_url = f"{dl_prefix}other-package_2.5.0-r1_all.ipk"
                elif state_srv["evil_url_mode"] == "query":
                    core_ipk_url = f"{dl_prefix}luci-app-ps5block-core_2.5.0-r1_all.ipk?redirect=evil"
                elif state_srv["evil_url_mode"] == "encoded":
                    core_ipk_url = f"{base_url}/releases/download/v2.5.0/%2e%2e/luci-app-ps5block-core_2.5.0-r1_all.ipk"
                if self.path == "/release-manifest.json":
                    state_srv["manifest_hits"] += 1
                    bad_sha = "0" * 64
                    mf = {
                        "schema": 1,
                        "version": "2.5.0",
                        "release": 1,
                        "full_version": "2.5.0-r1",
                        "tag": "v2.5.0",
                        "published_at": "2026-12-28T06:30:00Z",
                        "release_url": "https://github.com/sumuen/qwrt-ps5-jailbreak/releases/tag/v2.5.0",
                        "notes_zh": "测试新版说明",
                        "notes_en": "Test release notes",
                        "packages": {
                            "standard_ipk": {
                                "filename": "luci-app-ps5block_2.5.0-r1_all.ipk",
                                "size": len(pkg_std_ipk),
                                "sha256": bad_sha if state_srv["tamper_sha"] else hashlib.sha256(pkg_std_ipk).hexdigest(),
                                "github_url": f"{dl_prefix}luci-app-ps5block_2.5.0-r1_all.ipk",
                            },
                            "core_ipk": {
                                "filename": "luci-app-ps5block-core_2.5.0-r1_all.ipk",
                                "size": len(pkg_core_ipk),
                                "sha256": hashlib.sha256(pkg_core_ipk).hexdigest(),
                                "github_url": core_ipk_url,
                            },
                            "standard_apk": {
                                "filename": "luci-app-ps5block-2.5.0-r1.apk",
                                "size": len(pkg_std_apk),
                                "sha256": hashlib.sha256(pkg_std_apk).hexdigest(),
                                "github_url": f"{dl_prefix}luci-app-ps5block-2.5.0-r1.apk",
                            },
                            "core_apk": {
                                "filename": "luci-app-ps5block-core-2.5.0-r1.apk",
                                "size": len(pkg_core_apk),
                                "sha256": hashlib.sha256(pkg_core_apk).hexdigest(),
                                "github_url": f"{dl_prefix}luci-app-ps5block-core-2.5.0-r1.apk",
                            },
                        },
                    }
                    body = json.dumps(mf).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return

                if self.path.startswith("/broken-mirror/"):
                    state_srv["mirror_hits"] += 1
                    self.send_response(502)
                    self.end_headers()
                    return

                files = {
                    "/releases/download/v2.5.0/luci-app-ps5block_2.5.0-r1_all.ipk": pkg_std_ipk,
                    "/releases/download/v2.5.0/luci-app-ps5block-core_2.5.0-r1_all.ipk": pkg_core_ipk,
                    "/releases/download/v2.5.0/luci-app-ps5block-2.5.0-r1.apk": pkg_std_apk,
                    "/releases/download/v2.5.0/luci-app-ps5block-core-2.5.0-r1.apk": pkg_core_apk,
                }
                if self.path in files:
                    state_srv["pkg_hits"] += 1
                    data = files[self.path]
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return
                self.send_response(404)
                self.end_headers()

        srv = HTTPServer(("127.0.0.1", 0), MockReleaseHandler)
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        base_url = f"http://127.0.0.1:{srv.server_port}"
        opkg_log = self.base / "opkg-install.log"
        opkg_delay_file = self.base / "opkg-delay"
        opkg_delay_file.write_text("0", encoding="utf-8")
        tier_mode_file = self.base / "tier.mode"
        tier_mode_file.write_text("core", encoding="utf-8")
        df_free_kb_file = self.base / "df-free-kb"
        df_free_kb_file.write_text("65536", encoding="utf-8")

        try:
            # Mock df for deterministic dual free-space testing
            self.write_mock_bin(
                "df",
                "#!/bin/sh\n"
                f'kb="$(cat "{df_free_kb_file}")"\n'
                'printf "Filesystem 1K-blocks Used Available Use%% Mounted on\\n"\n'
                'printf "/dev/root 131072 65536 %s 50%% %s\\n" "$kb" "${2:-/}"\n',
            )
            self.write_mock_bin(
                "opkg",
                "#!/bin/sh\n"
                f'tier="$(cat "{tier_mode_file}")"\n'
                'if [ "$1" = "status" ]; then\n'
                '  if [ "$tier" = "core" ] && [ "$2" = "luci-app-ps5block-core" ]; then echo "Status: install user installed"; exit 0; fi\n'
                '  if [ "$tier" = "standard" ] && [ "$2" = "luci-app-ps5block" ]; then echo "Status: install user installed"; exit 0; fi\n'
                "  exit 1\n"
                'elif [ "$1" = "install" ]; then\n'
                f'  d="$(cat "{opkg_delay_file}")"\n'
                '  [ "$d" != "0" ] && sleep "$d"\n'
                f'  printf "%s\\n" "$*" >> "{opkg_log}"\n'
                '  echo "Upgrading package OK"\n'
                "  exit 0\n"
                "fi\n"
                "exit 1\n",
            )

            common_env = {
                "PS5BLOCK_MANIFEST_URLS": f"{base_url}/release-manifest.json",
                "PS5BLOCK_ALLOWED_DL_PREFIX": f"{base_url}/releases/download/",
                "PS5BLOCK_TEST_ALLOW_HTTP_ORIGIN": "1",
            }

            # 1. Core tier isolation: -core MUST pick core_ipk, NEVER standard_ipk, and populate 24h /tmp cache
            chk1 = self.run_ps5block("update-check", extra_env=common_env)
            self.assertEqual(chk1.returncode, 0, chk1.stderr)
            d1 = json.loads(chk1.stdout)
            self.assertEqual(d1["result"], 0)
            self.assertTrue(d1["update_available"])
            self.assertEqual(d1["tier"], "core")
            self.assertEqual(d1["pkg_manager"], "opkg")
            self.assertEqual(d1["asset_name"], "luci-app-ps5block-core_2.5.0-r1_all.ipk")
            self.assertFalse(d1["cached"])
            self.assertTrue(d1["space_ok"])
            self.assertEqual(state_srv["manifest_hits"], 1)

            # 2. Second non-forced check hits 24h cache without network call; force check bypasses cache
            chk2 = self.run_ps5block("update-check", extra_env=common_env)
            d2 = json.loads(chk2.stdout)
            self.assertTrue(d2["cached"])
            self.assertEqual(state_srv["manifest_hits"], 1)

            chk3 = self.run_ps5block("update-check", "force", extra_env=common_env)
            d3 = json.loads(chk3.stdout)
            self.assertFalse(d3["cached"])
            self.assertEqual(state_srv["manifest_hits"], 2)

            # 3. Untrusted origin, path traversal (..), filename mismatch, query string, and %-encoding must ALL be rejected
            for mode in ("origin", "traversal", "filename_mismatch", "query", "encoded"):
                state_srv["evil_url_mode"] = mode
                chk_evil = self.run_ps5block("update-check", "force", extra_env=common_env)
                d_evil = json.loads(chk_evil.stdout)
                self.assertEqual(d_evil["result"], 1, f"Evil URL mode {mode!r} was not rejected!")
                self.assertIn("origin", d_evil["error"])
            state_srv["evil_url_mode"] = ""

            # 4. Switch to standard tier + test SHA-256 mismatch strictly aborts without calling opkg
            tier_mode_file.write_text("standard", encoding="utf-8")
            state_srv["tamper_sha"] = True
            st_bad = self.run_ps5block("update-start", "http://evil.invalid/ignored.ipk", extra_env=common_env)
            self.assertEqual(st_bad.returncode, 0, st_bad.stderr)
            self.assertEqual(json.loads(st_bad.stdout)["status"], "started")

            final_bad = {}
            for _ in range(40):
                time.sleep(0.1)
                final_bad = json.loads(self.run_ps5block("update-status", extra_env=common_env).stdout)
                if final_bad["state"] in ("done", "failed"):
                    break
            self.assertEqual(final_bad["state"], "failed")
            self.assertIn("SHA-256 mismatch", final_bad["error"])
            self.assertFalse(opkg_log.exists(), "opkg must NEVER execute when SHA-256 verification fails")
            self.assertFalse(self.lock_dir.exists())
            state_srv["tamper_sha"] = False

            # 5. Low disk space aborts cleanly before downloading
            df_free_kb_file.write_text("512", encoding="utf-8")
            chk_low = self.run_ps5block("update-check", "force", extra_env=common_env)
            self.assertFalse(json.loads(chk_low.stdout)["space_ok"])
            hits_before_low = state_srv["pkg_hits"]
            self.run_ps5block("update-start", extra_env=common_env)
            final_low = {}
            for _ in range(40):
                time.sleep(0.1)
                final_low = json.loads(self.run_ps5block("update-status", extra_env=common_env).stdout)
                if final_low["state"] in ("done", "failed"):
                    break
            self.assertEqual(final_low["state"], "failed")
            self.assertIn("Need", final_low["error"])
            self.assertEqual(state_srv["pkg_hits"], hits_before_low, "Low-space pre-check must abort before downloading")
            df_free_kb_file.write_text("65536", encoding="utf-8")

            # 6. Happy path: mirror prefix fallback -> direct download -> SHA-256 OK -> concurrent lock busy -> opkg done
            self.write_uci_kv({"ps5block.main.update_mirror_prefix": f"{base_url}/broken-mirror/"})
            opkg_delay_file.write_text("0.6", encoding="utf-8")
            st_go = self.run_ps5block("update-start", extra_env=common_env)
            self.assertEqual(json.loads(st_go.stdout)["status"], "started")

            # Concurrent second update-start must be rejected with busy
            time.sleep(0.15)
            st_busy = self.run_ps5block("update-start", extra_env=common_env)
            self.assertEqual(st_busy.returncode, 1)
            self.assertEqual(json.loads(st_busy.stdout)["status"], "busy")

            final_ok = {}
            for _ in range(50):
                time.sleep(0.1)
                final_ok = json.loads(self.run_ps5block("update-status", extra_env=common_env).stdout)
                if final_ok["state"] in ("done", "failed"):
                    break
            self.assertEqual(final_ok["state"], "done", final_ok)
            self.assertEqual(final_ok["progress"], 100)
            self.assertEqual(final_ok["target_version"], "2.5.0")
            self.assertGreaterEqual(state_srv["mirror_hits"], 1)
            self.assertIn("luci-app-ps5block_2.5.0-r1_all.ipk", opkg_log.read_text(encoding="utf-8"))
            self.assertFalse((self.tmp_dir / "luci-app-ps5block_2.5.0-r1_all.ipk").exists())
            self.assertFalse(self.lock_dir.exists())

            # 7. apk v3 detection + downloader fallback chain (no curl -> uclient-fetch -> wget)
            self.write_mock_bin(
                "apk",
                "#!/bin/sh\n"
                'if [ "$1" = "--version" ]; then echo "apk-tools 3.0.0_rc5, compiled for aarch64"; exit 0; fi\n'
                'if [ "$1" = "info" ] && [ "$2" = "-e" ] && [ "$3" = "luci-app-ps5block" ]; then exit 0; fi\n'
                "exit 1\n",
            )
            chk_apk = self.run_ps5block("update-check", "force", extra_env=common_env)
            d_apk = json.loads(chk_apk.stdout)
            self.assertEqual(d_apk["pkg_manager"], "apk")
            self.assertEqual(d_apk["asset_name"], "luci-app-ps5block-2.5.0-r1.apk")

            # Test uclient-fetch fallback when curl is absent (isolated PATH without system curl)
            fb_dir = self.base / "fb-bin"
            fb_dir.mkdir()
            for tool in ("awk", "sed", "grep", "tr", "head", "tail", "cat", "rm", "mv", "mkdir", "date", "df", "sha256sum", "base64", "python3", "readlink", "setsid"):
                found = shutil.which(tool)
                if found:
                    (fb_dir / tool).symlink_to(found)
            for m in self.mock_bin.iterdir():
                dst = fb_dir / m.name
                if dst.exists() or dst.is_symlink():
                    dst.unlink()
                dst.symlink_to(m)
            uc_log = self.base / "uclient-fetch.log"
            uc_bin = fb_dir / "uclient-fetch"
            uc_bin.write_text(
                "#!/usr/bin/env python3\n"
                "import sys, urllib.request\n"
                f"open('{uc_log}', 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
                "out = sys.argv[sys.argv.index('-O') + 1]\n"
                "url = sys.argv[-1]\n"
                "urllib.request.urlretrieve(url, out)\n",
                encoding="utf-8",
            )
            uc_bin.chmod(uc_bin.stat().st_mode | stat.S_IXUSR)
            chk_uc = self.run_ps5block("update-check", "force", extra_env=common_env, path_override=str(fb_dir))
            self.assertEqual(chk_uc.returncode, 0, chk_uc.stderr)
            self.assertEqual(json.loads(chk_uc.stdout)["result"], 0)
            self.assertTrue(uc_log.exists(), "uclient-fetch fallback should have been invoked when curl is absent")

            # Remove uclient-fetch, provide wget -> downloads via wget
            uc_bin.unlink()
            wg_log = self.base / "wget.log"
            wg_bin = fb_dir / "wget"
            wg_bin.write_text(
                "#!/usr/bin/env python3\n"
                "import sys, urllib.request\n"
                f"open('{wg_log}', 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
                "out = sys.argv[sys.argv.index('-O') + 1]\n"
                "url = sys.argv[-1]\n"
                "urllib.request.urlretrieve(url, out)\n",
                encoding="utf-8",
            )
            wg_bin.chmod(wg_bin.stat().st_mode | stat.S_IXUSR)
            chk_wg = self.run_ps5block("update-check", "force", extra_env=common_env, path_override=str(fb_dir))
            self.assertEqual(chk_wg.returncode, 0, chk_wg.stderr)
            self.assertEqual(json.loads(chk_wg.stdout)["result"], 0)
            self.assertTrue(wg_log.exists(), "wget fallback should have been invoked when curl and uclient-fetch are absent")

            # 8. QWRT start-stop-daemon detach fallback (no setsid in PATH) must pass -S -b -m -p <lock>/ssd.pid
            ssd_dir = self.base / "ssd-bin"
            ssd_dir.mkdir()
            for tool in ("awk", "sed", "grep", "tr", "head", "tail", "cat", "rm", "mv", "mkdir", "date", "sha256sum", "base64", "python3", "readlink", "curl", "dirname", "sleep"):
                found = shutil.which(tool)
                if found:
                    (ssd_dir / tool).symlink_to(found)
            for m in self.mock_bin.iterdir():
                if m.name == "apk":
                    continue
                dst = ssd_dir / m.name
                if dst.exists() or dst.is_symlink():
                    dst.unlink()
                dst.symlink_to(m)
            ssd_log = self.base / "ssd.log"
            ssd_bin = ssd_dir / "start-stop-daemon"
            ssd_bin.write_text(
                "#!/usr/bin/env python3\n"
                "import os, subprocess, sys\n"
                f"open('{ssd_log}', 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
                "args = sys.argv[1:]\n"
                "sep = args.index('--')\n"
                "exec_bin = args[args.index('-x') + 1]\n"
                "pid_file = args[args.index('-p') + 1]\n"
                "p = subprocess.Popen([exec_bin] + args[sep + 1:], start_new_session=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
                "open(pid_file, 'w').write(str(p.pid) + '\\n')\n",
                encoding="utf-8",
            )
            ssd_bin.chmod(ssd_bin.stat().st_mode | stat.S_IXUSR)
            opkg_delay_file.write_text("0", encoding="utf-8")
            self.write_uci_kv({})
            st_ssd = self.run_ps5block("update-start", extra_env=common_env, path_override=str(ssd_dir))
            self.assertEqual(st_ssd.returncode, 0, st_ssd.stderr)
            self.assertEqual(json.loads(st_ssd.stdout)["status"], "started")
            final_ssd = {}
            for _ in range(50):
                time.sleep(0.1)
                final_ssd = json.loads(self.run_ps5block("update-status", extra_env=common_env, path_override=str(ssd_dir)).stdout)
                if final_ssd["state"] in ("done", "failed"):
                    break
            self.assertEqual(final_ssd["state"], "done", final_ssd)
            ssd_cmdline = ssd_log.read_text(encoding="utf-8")
            self.assertIn("-S -b -m -p", ssd_cmdline)
            self.assertIn("ssd.pid -x /bin/sh --", ssd_cmdline)
            self.assertFalse(self.lock_dir.exists())
        finally:
            srv.shutdown()
            srv.server_close()

    def test_status_json_fast_mode_caching_and_single_nft_dump(self) -> None:
        arp_file = self.base / "arp"
        arp_file.write_text(
            "IP address HW type Flags HW address Mask Device\n"
            "192.168.3.110 0x1 0x2 B4:1F:4D:AA:BB:CC * br-lan\n",
            encoding="utf-8",
        )
        leases_file = self.base / "leases"
        leases_file.write_text(
            "1798490000 b4:1f:4d:aa:bb:cc 192.168.3.110 PS5-LivingRoom *\n",
            encoding="utf-8",
        )
        conntrack_file = self.base / "nf_conntrack"
        conntrack_file.write_text(
            "ipv4     2 tcp      6 431999 ESTABLISHED src=192.168.3.99 dst=1.1.1.1 sport=51000 dport=443 packets=5 bytes=300 src=1.1.1.1 dst=192.168.3.99 sport=443 dport=51000 packets=4 bytes=400 [ASSURED]\n"
            "ipv4     2 udp      17 29 src=192.168.3.110 dst=8.8.8.8 sport=53000 dport=53 packets=3 bytes=210 src=192.168.3.1 dst=192.168.3.110 sport=5553 dport=53000 packets=3 bytes=240 [ASSURED]\n",
            encoding="utf-8",
        )
        oc_conf = self.base / "openclash"
        oc_conf.write_text("# mock\n", encoding="utf-8")
        opkg_info_dir = self.base / "opkg-info"
        opkg_info_dir.mkdir()
        (opkg_info_dir / "luci-app-ps5block.control").write_text(
            "Package: luci-app-ps5block\nVersion: 2.3.4-r1\n", encoding="utf-8"
        )

        # Alive PID files for isolated :5553 sinkhole and :5554 IPv6 guard
        (self.state_dir / "dnsmasq.pid").write_text(f"{os.getpid()}\n", encoding="utf-8")
        (self.state_dir / "dnsmasq-v6guard.pid").write_text(f"{os.getpid()}\n", encoding="utf-8")

        nft_log = self.base / "nft.log"
        nslookup_log = self.base / "nslookup.log"
        probe_log = self.base / "probe.log"
        opkg_log = self.base / "opkg.log"
        uci_log = self.base / "uci.log"

        self.write_mock_bin(
            "uci",
            "#!/bin/sh\n"
            'if [ "$1" = "-q" ]; then shift; fi\n'
            f'echo "$*" >> "{uci_log}"\n'
            'if [ "$1" = "get" ]; then\n'
            f'  awk -F"|" -v k="$2" \'$1 == k {{ print $2; found=1; exit }} END {{ exit !found }}\' "{self.uci_file}"\n'
            "  exit $?\n"
            'elif [ "$1" = "show" ] && [ -n "$2" ]; then\n'
            f'  awk -F"|" -v p="$2." \'index($1, p) == 1 {{ print $1 "=" $2 }}\' "{self.uci_file}"\n'
            "  exit 0\n"
            "fi\n"
            "exit 0\n",
        )
        self.write_mock_bin(
            "opkg",
            "#!/bin/sh\n"
            f'echo "$*" >> "{opkg_log}"\n'
            "exit 1\n",
        )
        self.write_mock_bin(
            "pidof",
            "#!/bin/sh\n"
            'if [ "$1" = "clash_meta" ]; then echo 4242; exit 0; fi\n'
            "exit 1\n",
        )
        self.write_mock_bin(
            "ubus",
            "#!/bin/sh\n"
            'if [ "$1" = "call" ] && [ "$2" = "network.interface.lan" ]; then\n'
            '  printf \'{"l3_device":"br-lan","ipv4-address":[{"address":"192.168.3.1","mask":24}]}\\n\'\n'
            "  exit 0\n"
            "fi\n"
            "exit 1\n",
        )
        self.write_mock_bin(
            "nft",
            "#!/bin/sh\n"
            f'echo "$*" >> "{nft_log}"\n'
            'case "$*" in\n'
            '  "-t list table inet fw4")\n'
            '    cat <<\'FW4_EOF\'\n'
            "table inet fw4 {\n"
            "\tset china_ip_route {\n"
            "\t\ttype ipv4_addr\n"
            "\t}\n"
            "\tset lan_ac_black_ips {\n"
            "\t\ttype ipv4_addr\n"
            "\t}\n"
            "\tchain dstnat {\n"
            "\t\ttype nat hook prerouting priority dstnat; policy accept;\n"
            "\t\tiifname vmap {\n"
            '\t\t\t"br-lan" : jump dstnat_lan\n'
            "\t\t}\n"
            '\t\tmeta nfproto ipv4 udp dport 53 counter packets 20 bytes 1600 redirect to :53 comment "OpenClash DNS Hijack"\n'
            '\t\tip6 nexthdr udp udp dport 53 counter packets 10 bytes 800 redirect to :53 comment "OpenClash DNS Hijack"\n'
            "\t}\n"
            "\tchain openclash {\n"
            "\t\tip saddr @lan_ac_black_ips counter packets 42 bytes 3000 return\n"
            "\t}\n"
            "\tchain openclash_v6 {\n"
            "\t\ttype nat hook prerouting priority dstnat; policy accept;\n"
            "\t}\n"
            "\tchain openclash_mangle {\n"
            "\t\tip saddr @lan_ac_black_ips counter packets 17 bytes 1200 return\n"
            "\t}\n"
            "\tchain openclash_mangle_v6 {\n"
            "\t\ttype filter hook prerouting priority mangle; policy accept;\n"
            "\t}\n"
            "}\n"
            "FW4_EOF\n"
            "    ;;\n"
            '  "list set inet fw4 lan_ac_black_ips")\n'
            '    printf "set lan_ac_black_ips {\\n\\telements = { 192.168.3.110 }\\n}\\n" ;;\n'
            '  "list table inet ps5block")\n'
            '    cat <<\'NFT_EOF\'\n'
            "table inet ps5block {\n"
            "\tset doh4 {\n"
            "\t\ttype ipv4_addr\n"
            "\t\telements = { 1.1.1.1,\n"
            "\t\t\t     8.8.8.8 }\n"
            "\t}\n"
            "\tset doh6 {\n"
            "\t\ttype ipv6_addr\n"
            "\t\telements = { 2606:4700:4700::1111 }\n"
            "\t}\n"
            "\tset upd4 {\n"
            "\t\ttype ipv4_addr\n"
            "\t\telements = { 203.0.113.9, 198.51.100.7 }\n"
            "\t}\n"
            "\tset upd6 {\n"
            "\t\ttype ipv6_addr\n"
            "\t\telements = { 2600:1408::1, 2600:1408::2,\n"
            "\t\t\t     2600:1408::3 }\n"
            "\t}\n"
            "\tchain dns_redirect {\n"
            '\t\tiifname @lan_if meta nfproto ipv4 ip saddr @console_ips meta l4proto { tcp, udp } th dport 53 counter packets 12 bytes 960 redirect to :5553 comment "force_dns"\n'
            '\t\tiifname @lan_if meta nfproto ipv6 meta l4proto { tcp, udp } th dport 53 fib daddr type != local counter packets 7 bytes 560 redirect to :5554 comment "force_dns_v6_lan"\n'
            "\t}\n"
            "\tchain block {\n"
            '\t\tiifname @lan_if ip daddr @upd4 counter packets 3 bytes 180 drop comment "l3_v4"\n'
            '\t\tiifname @lan_if ip6 daddr @upd6 counter packets 4 bytes 320 drop comment "l3_v6_lan"\n'
            '\t\tiifname @lan_if ip daddr @doh4 counter packets 2 bytes 120 drop comment "doh4"\n'
            "\t}\n"
            "\tchain forward_guard {\n"
            '\t\tiifname @lan_if meta nfproto ipv6 meta l4proto { tcp, udp } th dport 53 counter packets 1 bytes 80 drop comment "force_dns_v6_lan_leak"\n'
            "\t}\n"
            "}\n"
            "NFT_EOF\n"
            "    ;;\n"
            "  *) exit 1 ;;\n"
            "esac\n",
        )
        self.write_mock_bin(
            "nslookup",
            "#!/bin/sh\n"
            f'echo "$*" >> "{nslookup_log}"\n'
            'if [ "$1" = "--help" ]; then printf "BusyBox v1.33.2\\nUsage: nslookup HOST [SERVER]\\n"; exit 0; fi\n'
            'printf "Server:\\t192.168.3.1\\nAddress:\\t192.168.3.1:5553\\n\\n** server can\\047t find dus01.ps5.update.playstation.net: NXDOMAIN\\n"\n'
            "exit 1\n",
        )
        self.write_mock_bin(
            "ping",
            "#!/bin/sh\n"
            f'echo "ping $*" >> "{probe_log}"\n'
            "exit 0\n",
        )
        self.write_mock_bin(
            "curl",
            "#!/bin/sh\n"
            f'echo "curl $*" >> "{probe_log}"\n'
            'printf "200"\n'
            "exit 0\n",
        )
        self.write_mock_bin(
            "nc",
            "#!/bin/sh\n"
            'if [ "$1" = "--help" ]; then printf "BusyBox v1.33.2\\nUsage: nc [-w SEC]\\n"; exit 0; fi\n'
            f'echo "nc $*" >> "{probe_log}"\n'
            "exit 0\n",
        )

        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "ip",
            "ps5block.main.dns_block": "1",
            "ps5block.main.force_dns": "1",
            "ps5block.main.block_doh": "1",
            "ps5block.main.l3_block": "1",
            "ps5block.main.blocklist": "all",
            "ps5block.main.jb_host_enabled": "0",
            "dhcp.@dnsmasq[0].port": "53",
            "dhcp.lan.ra": "server",
            "dhcp.lan.dhcpv6": "server",
            "dhcp.@host[0]": "host",
            "dhcp.@host[0].ip": "'192.168.3.111'",
            "dhcp.@host[0].mac": "'00:D9:D1:11:22:33'",
            "dhcp.@host[0].name": "'PS5-Slim'",
            "openclash.config.en_mode": "redir-host",
            "openclash.config.proxy_mode": "rule",
            "openclash.config.enable_redirect_dns": "2",
            "openclash.config.ipv6_enable": "1",
            "openclash.config.lan_ac_mode": "0",
        })
        env = {
            "PS5BLOCK_ARP": str(arp_file),
            "PS5BLOCK_LEASES": str(leases_file),
            "PS5BLOCK_CONNTRACK": str(conntrack_file),
            "PS5BLOCK_OC_CONF": str(oc_conf),
            "PS5BLOCK_OC_INIT": str(oc_conf),
            "PS5BLOCK_OPKG_INFO_DIR": str(opkg_info_dir),
            "PS5BLOCK_SKIP_PROBE": "0",
        }

        # 1. Cold --fast: zero probe/nslookup/opkg/conntrack/list-chain forks, single ps5block + single fw4 dump
        r_cold = self.run_ps5block("status-json", "--fast", extra_env=env)
        self.assertEqual(r_cold.returncode, 0, r_cold.stderr)
        d_cold = json.loads(r_cold.stdout)
        self.assertTrue(d_cold["fast"])
        self.assertEqual(d_cold["tier"], "standard")
        self.assertFalse(opkg_log.exists(), "pkg_tier_detect should use .control stat without forking opkg")
        self.assertFalse(probe_log.exists(), "cold --fast must not run live ping/curl/nc probes")
        self.assertFalse(nslookup_log.exists(), "cold --fast must not run nslookup")
        self.assertEqual(d_cold["activity"], [], "cold --fast must skip conntrack activity scan")
        nft_calls_cold = nft_log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(nft_calls_cold.count("list table inet ps5block"), 1)
        self.assertEqual(nft_calls_cold.count("-t list table inet fw4"), 1)
        self.assertEqual(nft_calls_cold.count("list set inet fw4 lan_ac_black_ips"), 1)
        self.assertFalse(any(c.startswith("list set inet ps5block ") for c in nft_calls_cold))
        self.assertFalse(any(c.startswith("list chain inet fw4 ") for c in nft_calls_cold))
        self.assertNotIn("list tables", nft_calls_cold)
        uci_calls_cold = uci_log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(uci_calls_cold.count("show ps5block"), 1)
        self.assertEqual(uci_calls_cold.count("show openclash"), 1)
        self.assertFalse(any(c.startswith("get ps5block.main.") for c in uci_calls_cold), uci_calls_cold)
        self.assertFalse(any(c.startswith("get openclash.config.") for c in uci_calls_cold), uci_calls_cold)
        # Single-pass uci show dhcp discovered static PS5-Slim host too
        console_ips = {c["ip"] for c in d_cold["consoles"]}
        self.assertEqual(console_ips, {"192.168.3.110", "192.168.3.111"})
        # Single-pass fw4 table dump parsed chains, vmap-followed dstnat hijack, and black_ips set
        oc_cold = d_cold["integrations"]["openclash"]
        self.assertTrue(oc_cold["chain_v4"] and oc_cold["chain_v6"] and oc_cold["chain_udp"] and oc_cold["chain_udp6"])
        self.assertEqual(oc_cold["bypass_tcp_packets"], 42)
        self.assertEqual(oc_cold["bypass_udp_packets"], 17)
        self.assertEqual(oc_cold["bypassed_consoles"], ["192.168.3.110"])
        self.assertEqual(oc_cold["dns_hijack_v4_port"], "53")
        self.assertEqual(oc_cold["dns_hijack_v6_port"], "53")
        self.assertEqual(d_cold["layers"]["doh"]["v4"], 2)
        self.assertEqual(d_cold["layers"]["doh"]["v6"], 1)
        self.assertEqual(d_cold["layers"]["l3"]["v4"], 2)
        self.assertEqual(d_cold["layers"]["l3"]["v6"], 3)
        self.assertEqual(d_cold["layers"]["force_dns"]["packets"], 19)
        self.assertEqual(d_cold["layers"]["l3"]["packets"], 7)
        self.assertEqual(d_cold["probed_at"], 0)
        self.assertEqual(d_cold["consoles"][0]["jb_state"], "unknown")
        self.assertEqual(d_cold["ipv6_check"]["overall"], "checking")
        self.assertEqual(d_cold["ipv6_check"]["aaaa_test"], "skipped")
        self.assertEqual(oc_cold["dns_coop"], "checking")
        self.assertEqual(oc_cold["health"], "ok")
        self.assertNotIn("openclash_dns_bypass", d_cold["warnings"])

        # 2. Full status-json: runs live parallel probes + parallel nslookup (<=1 --help) + bulk-read conntrack
        nft_log.unlink()
        r_full = self.run_ps5block("status-json", extra_env=env)
        self.assertEqual(r_full.returncode, 0, r_full.stderr)
        d_full = json.loads(r_full.stdout)
        self.assertFalse(d_full["fast"])
        self.assertGreater(d_full["probed_at"], 0)
        self.assertEqual(d_full["consoles"][0]["jb_state"], "jailbroken")
        self.assertTrue(d_full["consoles"][0]["pldmgr_open"])
        self.assertTrue(d_full["consoles"][0]["elfldr_open"])
        self.assertEqual(len(d_full["activity"]), 1)
        self.assertEqual(d_full["activity"][0]["src"], "192.168.3.110")
        self.assertTrue(d_full["activity"][0]["redirected"])
        self.assertEqual(d_full["layers"]["dns"]["test"], "blocked")
        self.assertEqual(d_full["layers"]["dns"]["aaaa_test"], "blocked")
        self.assertEqual(d_full["layers"]["dns"]["game_test"], "blocked")
        self.assertEqual(d_full["ipv6_check"]["overall"], "ok")
        self.assertEqual(d_full["ipv6_check"]["aaaa_test"], "blocked")
        self.assertEqual(d_full["integrations"]["openclash"]["dns_coop"], "ok")
        ns_lines = nslookup_log.read_text(encoding="utf-8").splitlines()
        self.assertLessEqual(ns_lines.count("--help"), 1, f"nslookup --help should run at most once: {ns_lines}")
        self.assertTrue((self.state_dir / "probe.cache").exists())
        self.assertTrue((self.state_dir / "dns-test.cache").exists())

        # 3. Warm --fast: hits both 60s caches with zero probe/nslookup forks and shows live-cached badges
        nft_log.unlink()
        nslookup_log.unlink()
        probe_log.unlink()
        r_warm = self.run_ps5block("status-json", "--fast", extra_env=env)
        self.assertEqual(r_warm.returncode, 0, r_warm.stderr)
        d_warm = json.loads(r_warm.stdout)
        self.assertTrue(d_warm["fast"])
        self.assertFalse(probe_log.exists(), "warm --fast must serve cached probes without probing")
        self.assertFalse(nslookup_log.exists(), "warm --fast must serve cached DNS checks without nslookup")
        self.assertEqual(d_warm["activity"], [])
        self.assertEqual(d_warm["probed_at"], d_full["probed_at"])
        self.assertEqual(d_warm["consoles"][0]["jb_state"], "jailbroken")
        self.assertTrue(d_warm["consoles"][0]["pldmgr_open"])
        self.assertEqual(d_warm["ipv6_check"]["overall"], "ok")
        self.assertEqual(d_warm["ipv6_check"]["aaaa_test"], "blocked")
        self.assertEqual(d_warm["integrations"]["openclash"]["dns_coop"], "ok")
        nft_calls_warm = nft_log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(nft_calls_warm.count("list table inet ps5block"), 1)
        self.assertEqual(nft_calls_warm.count("-t list table inet fw4"), 1)
        self.assertEqual(nft_calls_warm.count("list set inet fw4 lan_ac_black_ips"), 1)
        self.assertFalse(any(c.startswith("list set inet ps5block ") for c in nft_calls_warm))
        self.assertFalse(any(c.startswith("list chain inet fw4 ") for c in nft_calls_warm))

        # 4. Contract checks on rpcd + main.js fast first-paint hooks
        rpcd_src = (REPO_ROOT / "src/usr/libexec/rpcd/ps5block").read_text(encoding="utf-8")
        self.assertIn('"status": { "fast": true, "force": true }', rpcd_src)
        self.assertIn("status-json --fast", rpcd_src)
        self.assertIn("status-json --force", rpcd_src)
        main_js = (REPO_ROOT / "src/www/luci-static/resources/view/ps5block/main.js").read_text(encoding="utf-8")
        self.assertIn("params: [ 'fast', 'force' ]", main_js)
        self.assertIn("callStatus(true, false)", main_js)
        self.assertIn("v6.overall === 'checking'", main_js)
        self.assertIn("oc.dns_coop === 'checking'", main_js)

    def test_v237_px5g_cert_fallback_and_missing_cert_tool_error(self) -> None:
        cert_dir = self.base / "etc-ps5block"
        jb_root = self.base / "jb-www"
        jb_root.mkdir()
        (jb_root / "index.html").write_text("<html>ok</html>", encoding="utf-8")
        cgi_dir = self.base / "jb-cgi"
        cgi_dir.mkdir()
        for name in ("jb-http", "jb-https"):
            f = cgi_dir / name
            f.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            f.chmod(f.stat().st_mode | stat.S_IXUSR)

        # Build isolated PATH WITHOUT host openssl so px5g fallback and missing-tool paths are truly exercised
        iso_bin = self.base / "iso-cert-bin"
        iso_bin.mkdir()
        for tool in ("awk", "sed", "grep", "tr", "head", "tail", "cat", "rm", "mv", "mkdir", "chmod", "ln", "date", "sha256sum", "sort", "wc", "cut", "basename", "dirname", "sleep", "python3", "base64", "uname", "df"):
            found = shutil.which(tool)
            if found:
                (iso_bin / tool).symlink_to(found)
        for m in self.mock_bin.iterdir():
            dst = iso_bin / m.name
            if dst.exists() or dst.is_symlink():
                dst.unlink()
            dst.symlink_to(m)

        lan_ip_file = self.base / "lan.ip"
        lan_ip_file.write_text("192.168.2.1", encoding="utf-8")
        ubus_bin = iso_bin / "ubus"
        ubus_bin.write_text(
            "#!/bin/sh\n"
            f'ip="$(cat "{lan_ip_file}")"\n'
            'if [ "$1" = "call" ] && [ "$2" = "network.interface.lan" ]; then\n'
            '  printf \'{"l3_device":"br-lan","ipv4-address":[{"address":"%s","mask":24}]}\\n\' "$ip"\n'
            "  exit 0\n"
            "fi\n"
            "exit 1\n",
            encoding="utf-8",
        )
        ubus_bin.chmod(ubus_bin.stat().st_mode | stat.S_IXUSR)

        uhttpd_bin = iso_bin / "uhttpd"
        uhttpd_bin.write_text("#!/bin/sh\nsleep 30\n", encoding="utf-8")
        uhttpd_bin.chmod(uhttpd_bin.stat().st_mode | stat.S_IXUSR)

        px5g_log = self.base / "px5g.log"
        px5g_mode_file = self.base / "px5g.mode"
        px5g_mode_file.write_text("mbedtls_san", encoding="utf-8")
        px5g_bin = iso_bin / "px5g"
        px5g_bin.write_text(
            "#!/usr/bin/env python3\n"
            "import sys\n"
            f"open('{px5g_log}', 'a').write(' '.join(sys.argv[1:]) + '\\n')\n"
            f"mode = open('{px5g_mode_file}').read().strip()\n"
            "args = sys.argv[1:]\n"
            "if args[0] != 'selfsigned': sys.exit(2)\n"
            "if mode == 'legacy_no_addext' and '-addext' in args: sys.exit(1)\n"
            "for i, a in enumerate(args):\n"
            "    if a == '-addext' and i + 1 < len(args) and args[i + 1].startswith('subjectAltName=') and ',' in args[i + 1]:\n"
            "        sys.stderr.write('error: give one subjectAltName entry per -addext\\n')\n"
            "        sys.exit(1)\n"
            "keyout = args[args.index('-keyout') + 1]\n"
            "certout = args[args.index('-out') + 1]\n"
            "open(keyout, 'w').write('-----BEGIN PRIVATE KEY-----\\nMOCK\\n-----END PRIVATE KEY-----\\n')\n"
            "open(certout, 'w').write('-----BEGIN CERTIFICATE-----\\nMOCK\\n-----END CERTIFICATE-----\\n')\n",
            encoding="utf-8",
        )
        px5g_bin.chmod(px5g_bin.stat().st_mode | stat.S_IXUSR)

        self.write_uci_kv({
            "ps5block.main.enabled": "0",
            "ps5block.main.jb_host_enabled": "1",
            "ps5block.main.jb_host_root": str(jb_root),
        })
        base_extra = {
            "PS5BLOCK_JB_CERT_DIR": str(cert_dir),
            "PS5BLOCK_JB_CGI_DIR": str(cgi_dir),
            "PS5BLOCK_UHTTPD_BIN": str(uhttpd_bin),
            "PS5BLOCK_PX5G_BIN": str(px5g_bin),
        }

        # 1. Modern px5g-mbedtls fallback (without openssl): uses per-entry -addext SANs and records meta
        r_san = self.run_ps5block("jb-regen-cert", extra_env=base_extra, path_override=str(iso_bin))
        self.assertEqual(r_san.returncode, 0, r_san.stderr)
        self.assertTrue((cert_dir / "jb-host.crt").is_file())
        self.assertTrue((cert_dir / "jb-host.key").is_file())
        meta1 = (cert_dir / "jb-host.meta").read_text(encoding="utf-8")
        self.assertIn("lan_ip=192.168.2.1", meta1)
        self.assertIn("tool=px5g", meta1)
        px_calls1 = px5g_log.read_text(encoding="utf-8")
        self.assertIn("-addext subjectAltName=DNS:manuals.playstation.net", px_calls1)
        self.assertIn("-addext subjectAltName=IP:192.168.2.1", px_calls1)

        # 2. Legacy px5g without -addext (e.g. px5g-wolfssl / OpenWrt 22.03): falls back to CN=manuals.playstation.net
        px5g_log.unlink()
        px5g_mode_file.write_text("legacy_no_addext", encoding="utf-8")
        lan_ip_file.write_text("192.168.5.1", encoding="utf-8")
        r_leg = self.run_ps5block("jb-regen-cert", extra_env=base_extra, path_override=str(iso_bin))
        self.assertEqual(r_leg.returncode, 0, r_leg.stderr)
        px_calls2 = px5g_log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(px_calls2), 2, f"Expected SAN attempt then CN-only fallback: {px_calls2}")
        self.assertIn("-subj /CN=manuals.playstation.net/O=QWRT ps5block", px_calls2[1])
        self.assertIn("lan_ip=192.168.5.1", (cert_dir / "jb-host.meta").read_text(encoding="utf-8"))

        # 3. Neither openssl nor px5g present: explicit jb-host.error + jb_host_missing_cert_tool warning + diag-report visibility
        (cert_dir / "jb-host.crt").unlink()
        (cert_dir / "jb-host.key").unlink()
        px5g_bin.unlink()
        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "ip",
            "ps5block.main.jb_host_enabled": "1",
            "ps5block.main.jb_host_root": str(jb_root),
            "ps5block.main.l3_block": "0",
        })
        no_tool_extra = {**base_extra, "PS5BLOCK_PX5G_BIN": str(self.base / "no-px5g")}
        r_fail = self.run_ps5block("jb-regen-cert", extra_env=no_tool_extra, path_override=str(iso_bin))
        self.assertNotEqual(r_fail.returncode, 0)
        jb_err = (self.state_dir / "jb-host.error").read_text(encoding="utf-8")
        self.assertIn("neither openssl nor px5g found", jb_err)

        st_proc = self.run_ps5block("status-json", "--fast", extra_env=no_tool_extra, path_override=str(iso_bin))
        self.assertEqual(st_proc.returncode, 0, st_proc.stderr)
        st_obj = json.loads(st_proc.stdout)
        self.assertEqual(st_obj["jb_host"]["cert_tool"], "none")
        self.assertIn("neither openssl nor px5g found", st_obj["jb_host"]["error"])
        self.assertIn("jb_host_missing_cert_tool", st_obj["warnings"])
        self.assertNotIn("jb_host_not_running", st_obj["warnings"])

        diag_proc = self.run_ps5block("diag-report", extra_env=no_tool_extra, path_override=str(iso_bin))
        self.assertEqual(diag_proc.returncode, 0, diag_proc.stderr)
        self.assertIn("openssl=missing | px5g=missing", diag_proc.stdout)
        self.assertIn("cert_tool=none", diag_proc.stdout)
        self.assertIn("Last Error: jb_host: neither openssl nor px5g found", diag_proc.stdout)

    def test_v237_fw4_persist_autocreate_dual_region_refresh_and_diag_quotas(self) -> None:
        # 1. persist_ruleset auto-creates missing /usr/share/nftables.d/ruleset-post when parent dir exists (stock fw4)
        nft_parent = self.base / "nftables.d"
        nft_parent.mkdir()
        persist_file = nft_parent / "ruleset-post" / "98-ps5block.nft"
        self.assertFalse(persist_file.parent.exists())

        self.write_mock_bin("nft", "#!/bin/sh\nexit 0\n")
        self.write_mock_bin(
            "ubus",
            '#!/bin/sh\nprintf \'{"l3_device":"br-lan","ipv4-address":[{"address":"192.168.2.1","mask":24}]}\\n\'\n',
        )
        self.write_mock_bin(
            "dnsmasq",
            "#!/bin/sh\n"
            'for a in "$@"; do\n'
            '  if [ "$prev" = "-C" ]; then conf="$a"; fi\n'
            '  prev="$a"\n'
            "done\n"
            'pidf="$(awk -F= \'$1=="pid-file"{print $2}\' "$conf")"\n'
            'echo "$$" > "$pidf"\n'
            "exit 0\n",
        )
        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "ip",
            "ps5block.main.dns_block": "0",
            "ps5block.main.force_dns": "0",
            "ps5block.main.jb_host_enabled": "0",
            "ps5block.main.l3_block": "0",
            "ps5block.@console[0]": "console",
            "ps5block.@console[0].ip": "192.168.2.173",
            "ps5block.@console[0].enabled": "1",
        })
        r_apply = self.run_ps5block("apply", extra_env={"PS5BLOCK_FW4_PERSIST": str(persist_file)})
        self.assertEqual(r_apply.returncode, 0, r_apply.stderr)
        self.assertTrue(persist_file.is_file(), "persist_ruleset must auto-create missing ruleset-post directory")
        self.assertIn("table inet ps5block", persist_file.read_text(encoding="utf-8"))

        # 2. cfg_resolvers orders: user UCI > WAN resolv.conf.auto (excluding loopback) > domestic & global defaults
        resolv_auto = self.base / "resolv.conf.auto"
        resolv_auto.write_text(
            "# Interface wan\n"
            "nameserver 127.0.0.1\n"
            "nameserver ::1\n"
            "nameserver 192.168.1.1\n"
            "nameserver 211.136.112.50\n",
            encoding="utf-8",
        )
        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "ip",
            "ps5block.main.l3_block": "1",
            "ps5block.main.blocklist": "updates",
            "ps5block.main.resolver": "1.1.1.1 8.8.8.8",
            "ps5block.@console[0]": "console",
            "ps5block.@console[0].ip": "192.168.2.173",
            "ps5block.@console[0].enabled": "1",
            "firewall.@defaults[0].flow_offloading": "1",
        })
        res_list = self.run_ps5block("resolvers", extra_env={"PS5BLOCK_RESOLV_AUTO": str(resolv_auto)})
        self.assertEqual(res_list.returncode, 0, res_list.stderr)
        self.assertEqual(
            res_list.stdout.strip().split(),
            ["1.1.1.1", "8.8.8.8", "192.168.1.1", "211.136.112.50", "223.5.5.5", "119.29.29.29", "9.9.9.9"],
        )

        # 3. Pre-flight skips blocked overseas resolvers & 198.18 Fake-IPs, resolves cleanly via healthy WAN/domestic DNS
        ns_log = self.base / "ns-refresh.log"
        ns_mode = self.base / "ns-refresh.mode"
        ns_mode.write_text("china_direct", encoding="utf-8")
        self.write_mock_bin(
            "nslookup",
            "#!/bin/sh\n"
            'if [ "$1" = "--help" ]; then printf "Usage: nslookup [-type=QUERY_TYPE] HOST [DNS_SERVER]\\n"; exit 0; fi\n'
            f'mode="$(cat "{ns_mode}")"\n'
            'qtype="a"; host=""; srv=""\n'
            'for a in "$@"; do\n'
            '  case "$a" in\n'
            '    -type=*) qtype="${a#-type=}" ;;\n'
            '    *) if [ -z "$host" ]; then host="$a"; else srv="$a"; fi ;;\n'
            '  esac\n'
            'done\n'
            f'printf "%s|%s|%s\\n" "$srv" "$qtype" "$host" >> "{ns_log}"\n'
            'if [ "$mode" = "offline" ]; then exit 1; fi\n'
            'case "$srv" in\n'
            '  1.1.1.1|8.8.8.8|9.9.9.9) exit 1 ;;\n'
            '  192.168.1.1)\n'
            '    if [ "$qtype" = "a" ]; then\n'
            '      printf "Server:\\t192.168.1.1\\nAddress:\\t192.168.1.1:53\\n\\nName:\\t%s\\nAddress: 198.18.0.5\\n" "$host"\n'
            '    fi\n'
            '    exit 0 ;;\n'
            '  211.136.112.50|223.5.5.5|119.29.29.29)\n'
            '    if [ "$qtype" = "a" ]; then\n'
            '      printf "Server:\\t%s\\nAddress:\\t%s:53\\n\\nName:\\t%s\\nAddress: 23.50.10.20\\n" "$srv" "$srv" "$host"\n'
            '    else\n'
            '      printf "Server:\\t%s\\nAddress:\\t%s:53\\n\\nName:\\t%s\\nAddress: 2600:1408::1\\n" "$srv" "$srv" "$host"\n'
            '    fi\n'
            '    exit 0 ;;\n'
            'esac\n'
            "exit 1\n",
        )
        conntrack_log = self.base / "conntrack.log"
        self.write_mock_bin(
            "conntrack",
            "#!/bin/sh\n"
            f'printf "%s\\n" "$*" >> "{conntrack_log}"\n'
            "exit 0\n",
        )

        r_ref = self.run_ps5block(
            "refresh",
            extra_env={
                "PS5BLOCK_RESOLV_AUTO": str(resolv_auto),
                "PS5BLOCK_FW4_PERSIST": str(persist_file),
                "PS5BLOCK_RESOLVE_JOBS": "8",
            },
        )
        self.assertEqual(r_ref.returncode, 0, r_ref.stderr)
        self.assertEqual((self.state_dir / "upd4").read_text(encoding="utf-8").strip(), "23.50.10.20")
        self.assertEqual((self.state_dir / "upd6").read_text(encoding="utf-8").strip(), "2600:1408::1")
        ref_st = (self.state_dir / "refresh.state").read_text(encoding="utf-8").strip()
        self.assertTrue(ref_st.startswith("ok|"), ref_st)
        self.assertIn("211.136.112.50,223.5.5.5,119.29.29.29", ref_st)
        self.assertNotIn("192.168.1.1", ref_st)
        self.assertNotIn("1.1.1.1", ref_st)

        # Verify dead/Fake-IP resolvers were ONLY queried during 1-host preflight, NEVER for all update hosts
        ns_lines = ns_log.read_text(encoding="utf-8").splitlines()
        for dead in ("1.1.1.1", "8.8.8.8", "9.9.9.9", "192.168.1.1"):
            hits = [ln for ln in ns_lines if ln.startswith(dead + "|")]
            self.assertEqual(len(hits), 2, f"Dead/Fake-IP resolver {dead} should only see preflight a+aaaa: {hits}")

        # Verify surgical per-console conntrack delete ran under flow_offloading=1 (never global -F)
        ct_lines = conntrack_log.read_text(encoding="utf-8").splitlines()
        self.assertIn("-D -s 192.168.2.173", ct_lines)
        self.assertIn("-D -d 192.168.2.173", ct_lines)
        self.assertFalse(any("-F" in ln for ln in ct_lines))

        # 4. Offline router: preflight fails fast with zero 72-host storm and preserves previous upd4/upd6
        ns_log.unlink()
        ns_mode.write_text("offline", encoding="utf-8")
        r_off = self.run_ps5block(
            "refresh",
            extra_env={"PS5BLOCK_RESOLV_AUTO": str(resolv_auto), "PS5BLOCK_FW4_PERSIST": str(persist_file)},
        )
        self.assertEqual(r_off.returncode, 0, r_off.stderr)
        off_lines = ns_log.read_text(encoding="utf-8").splitlines()
        # Only 7 candidates × 2 (a+aaaa) = 14 preflight probes, zero full-host fan-out
        self.assertEqual(len(off_lines), 14, f"Offline refresh should abort after preflight: {len(off_lines)} queries")
        self.assertTrue((self.state_dir / "refresh.state").read_text(encoding="utf-8").startswith("unreachable|"))
        self.assertEqual((self.state_dir / "upd4").read_text(encoding="utf-8").strip(), "23.50.10.20")

        # 5. diag_listener_lines reserves balanced quota so 16 dual-stack :5553/:5554 lines NEVER crowd out :53
        self.write_mock_bin(
            "ss",
            "#!/bin/sh\n"
            'for p in tcp udp; do\n'
            '  for port in 5553 5554; do\n'
            '    printf "%s LISTEN 0 32 192.168.2.1:%s 0.0.0.0:* users:((\\"dnsmasq\\",pid=200,fd=4))\\n" "$p" "$port"\n'
            '    printf "%s LISTEN 0 32 [fd9c:941a:424d::1]:%s [::]:* users:((\\"dnsmasq\\",pid=200,fd=5))\\n" "$p" "$port"\n'
            '    printf "%s LISTEN 0 32 [fd9c:941a:424d:0:eee7:c2ff:fe97:2364]:%s [::]:* users:((\\"dnsmasq\\",pid=200,fd=6))\\n" "$p" "$port"\n'
            '    printf "%s LISTEN 0 32 [fe80::eee7:c2ff:fe97:2364]:%s [::]:* users:((\\"dnsmasq\\",pid=200,fd=7))\\n" "$p" "$port"\n'
            '  done\n'
            'done\n'
            'printf "tcp LISTEN 0 32 127.0.0.1:53 0.0.0.0:* users:((\\"dnsmasq\\",pid=100,fd=8))\\n"\n'
            'printf "udp UNCONN 0 0 127.0.0.1:53 0.0.0.0:* users:((\\"dnsmasq\\",pid=100,fd=9))\\n"\n',
        )
        r_diag = self.run_ps5block("diag-report", extra_env={"PS5BLOCK_FW4_PERSIST": str(persist_file)})
        self.assertEqual(r_diag.returncode, 0, r_diag.stderr)
        self.assertIn("tcp 192.168.2.1:5553 (dnsmasq)", r_diag.stdout)
        self.assertIn("udp 192.168.2.1:5554 (dnsmasq)", r_diag.stdout)
        self.assertIn("tcp 127.0.0.1:53 (dnsmasq)", r_diag.stdout)
        self.assertIn("udp 127.0.0.1:53 (dnsmasq)", r_diag.stdout)
        self.assertIn("refresh=unreachable", r_diag.stdout)

    def test_v240_uhttpd_cert_reuse_fallback_and_dual_presets(self) -> None:
        """v2.4.0: 3rd-level /etc/uhttpd.crt reuse fallback, preset online|lan_minimal, local=/#/ instant NXDOMAIN, and offline refresh cooldown."""
        # 1. 3rd-level TLS fallback: neither openssl nor px5g exists, but router's own /etc/uhttpd.crt + .key exist
        iso_bin = self.base / "iso_bin_v240"
        iso_bin.mkdir(exist_ok=True)
        for tool in ("sh", "awk", "sed", "grep", "cat", "chmod", "mv", "rm", "mkdir", "date", "tr", "head", "tail", "wc", "sort", "cut", "sleep", "cp", "cmp", "sha256sum", "base64", "uname", "df", "python3"):
            p = shutil.which(tool)
            if p and not (iso_bin / tool).exists():
                os.symlink(p, iso_bin / tool)
        for mock_name in ("uci", "nft", "ip", "ubus", "dnsmasq", "uhttpd"):
            src_mock = self.mock_bin / mock_name
            if src_mock.exists() and not (iso_bin / mock_name).exists():
                os.symlink(src_mock, iso_bin / mock_name)

        self.write_mock_bin(
            "uhttpd",
            "#!/bin/sh\nexit 0\n",
        )
        if not (iso_bin / "uhttpd").exists():
            os.symlink(self.mock_bin / "uhttpd", iso_bin / "uhttpd")

        cert_dir = self.base / "cert_v240"
        uhttpd_crt = self.base / "router_uhttpd.crt"
        uhttpd_key = self.base / "router_uhttpd.key"
        uhttpd_crt.write_text("-----BEGIN CERTIFICATE-----\nROUTER_LOCAL_CERT\n-----END CERTIFICATE-----\n", encoding="utf-8")
        uhttpd_key.write_text("-----BEGIN PRIVATE KEY-----\nROUTER_LOCAL_KEY\n-----END PRIVATE KEY-----\n", encoding="utf-8")

        self.write_uci_kv({
            "ps5block.main.enabled": "1",
            "ps5block.main.mode": "ip",
            "ps5block.main.jb_host_enabled": "1",
            "ps5block.main.jb_host_root": str(REPO_ROOT / "jb-host/www"),
        })

        env_reuse = self.base_env()
        env_reuse["PATH"] = str(iso_bin)
        env_reuse["PS5BLOCK_JB_CERT_DIR"] = str(cert_dir)
        env_reuse["PS5BLOCK_JB_CGI_DIR"] = str(REPO_ROOT / "src/usr/libexec/ps5block")
        env_reuse["PS5BLOCK_PX5G_BIN"] = str(self.base / "nonexistent-px5g")
        env_reuse["PS5BLOCK_UHTTPD_BIN"] = str(iso_bin / "uhttpd")
        env_reuse["PS5BLOCK_UHTTPD_CERT"] = str(uhttpd_crt)
        env_reuse["PS5BLOCK_UHTTPD_KEY"] = str(uhttpd_key)

        r_reuse = subprocess.run(
            ["/bin/sh", str(PS5BLOCK_SCRIPT), "jb-regen-cert"],
            env=env_reuse,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(r_reuse.returncode, 0, r_reuse.stderr)
        self.assertEqual((cert_dir / "jb-host.crt").read_text(encoding="utf-8"), uhttpd_crt.read_text(encoding="utf-8"))
        meta = (cert_dir / "jb-host.meta").read_text(encoding="utf-8")
        self.assertIn("tool=uhttpd-reuse", meta)
        self.assertIn("lan_ip=192.168.1.1", meta)

        r_st_reuse = subprocess.run(
            ["/bin/sh", str(PS5BLOCK_SCRIPT), "status-json", "--fast"],
            env=env_reuse,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(r_st_reuse.returncode, 0, r_st_reuse.stderr)
        st_reuse = json.loads(r_st_reuse.stdout)
        self.assertTrue(st_reuse["jb_host"]["cert_valid"])
        self.assertEqual(st_reuse["jb_host"]["cert_tool"], "uhttpd-reuse")

        # 2. preset lan_minimal: cuts WAN, disables L3/DoT/DoH, sets local=/#/ instant NXDOMAIN, clears IPv6 warnings
        def _cleanup_mock_pids() -> None:
            for pf in self.state_dir.glob("*.pid"):
                try:
                    os.kill(int(pf.read_text(encoding="utf-8").strip()), 9)
                except Exception:
                    pass
        self.addCleanup(_cleanup_mock_pids)
        self.write_mock_bin("nft", "#!/bin/sh\nexit 0\n")
        self.write_mock_bin(
            "dnsmasq",
            "#!/bin/sh\n"
            'conf=""\n'
            'while [ $# -gt 0 ]; do\n'
            '  if [ "$1" = "-C" ]; then conf="$2"; shift 2; continue; fi\n'
            '  shift\n'
            'done\n'
            'if [ -n "$conf" ] && [ -f "$conf" ]; then\n'
            '  pf="$(awk -F= \'$1=="pid-file"{print $2; exit}\' "$conf")"\n'
            '  if [ -n "$pf" ]; then\n'
            '    sleep 30 >/dev/null 2>&1 </dev/null &\n'
            '    echo $! > "$pf"\n'
            '  fi\n'
            'fi\n'
            "exit 0\n",
        )
        self.write_mock_bin(
            "uhttpd",
            "#!/bin/sh\n"
            'for a in "$@"; do [ "$a" = "-f" ] && exec sleep 30 </dev/null >/dev/null 2>&1; done\n'
            "exit 0\n",
        )
        cron_file = self.base / "crontabs_v240"
        cron_file.write_text("*/20 * * * * /usr/sbin/ps5block refresh >/dev/null 2>&1 #ps5block\n", encoding="utf-8")
        self.write_uci_kv({
            "ps5block.main.enabled": "0",
            "ps5block.main.mode": "ip",
            "ps5block.main.l3_block": "1",
            "ps5block.main.lan_only": "0",
            "ps5block.main.jb_host_root": str(REPO_ROOT / "jb-host/www"),
            "dhcp.lan.ra": "server",
            "dhcp.lan.dhcpv6": "disabled",
            "ps5block.@console[0]": "console",
            "ps5block.@console[0].ip": "192.168.2.173",
            "ps5block.@console[0].mac": "c0:15:1b:33:a1:e3",
            "ps5block.@console[0].enabled": "1",
        })
        preset_env = {
            "PS5BLOCK_CRON_FILE": str(cron_file),
            "PS5BLOCK_JB_CERT_DIR": str(cert_dir),
            "PS5BLOCK_JB_CGI_DIR": str(REPO_ROOT / "src/usr/libexec/ps5block"),
            "PS5BLOCK_UHTTPD_BIN": str(self.mock_bin / "uhttpd"),
            "PS5BLOCK_UHTTPD_CERT": str(uhttpd_crt),
            "PS5BLOCK_UHTTPD_KEY": str(uhttpd_key),
        }
        r_lan = self.run_ps5block(
            "preset",
            "lan_minimal",
            extra_env=preset_env,
        )
        self.assertEqual(r_lan.returncode, 0, r_lan.stderr)
        uci_after = self.uci_file.read_text(encoding="utf-8")
        self.assertIn("ps5block.main.enabled|1", uci_after)
        self.assertIn("ps5block.main.jb_host_enabled|1", uci_after)
        self.assertIn("ps5block.main.lan_only|1", uci_after)
        self.assertIn("ps5block.main.l3_block|0", uci_after)
        self.assertIn("ps5block.main.block_dot|0", uci_after)
        self.assertIn("ps5block.main.block_doh|0", uci_after)

        # In lan_minimal mode (l3_block=0), ps5block refresh returns cleanly after local sync with zero DNS queries
        ns_sentinel = self.base / "lan_minimal_ns.log"
        self.write_mock_bin(
            "nslookup",
            "#!/bin/sh\n"
            f'echo "$*" >> "{ns_sentinel}"\n'
            "exit 1\n",
        )
        r_ref_lan = self.run_ps5block("refresh")
        self.assertEqual(r_ref_lan.returncode, 0, r_ref_lan.stderr)
        self.assertFalse(ns_sentinel.exists(), "lan_minimal refresh must not invoke external nslookup")
        self.assertFalse((self.state_dir / "refresh.state").exists())

        # Isolated :5553 must use local=/#/ (instant NXDOMAIN for non-JB domains) and zero upstream server= lines
        dm_conf_lan = self.run_ps5block("dns-forwarder-conf").stdout
        self.assertIn("local=/#/", dm_conf_lan)
        self.assertNotIn("\nserver=", "\n" + dm_conf_lan)
        self.assertIn("host-record=manuals.playstation.net,192.168.1.1", dm_conf_lan)

        # Simulate active lan_only nft table + blocked AAAA on :5554 -> ipv6_check.overall == "ok" and ZERO ip_mode_ipv6_lan/l3_empty warnings
        self.write_mock_bin(
            "nft",
            "#!/bin/sh\n"
            'if [ "$1" = "list" ] && [ "$2" = "table" ]; then\n'
            '  printf "table inet ps5block {\\n  chain dns_redirect {\\n    iifname @lan_if meta nfproto ipv6 meta l4proto { tcp, udp } th dport 53 counter packets 3 bytes 240 redirect to :5554 comment \\"force_dns_v6_lan\\"\\n  }\\n  chain lan_only_guard {\\n    iifname @lan_if ip saddr @console_ips counter packets 5 bytes 400 drop comment \\"lan_only_v4\\"\\n    iifname @lan_if meta nfproto ipv6 ether saddr @consoles counter packets 2 bytes 160 drop comment \\"lan_only_v6\\"\\n  }\\n}\\n"\n'
            '  exit 0\n'
            'fi\n'
            'exit 0\n',
        )
        self.write_mock_bin(
            "nslookup",
            "#!/bin/sh\n"
            'if [ "$1" = "--help" ]; then echo "Usage: nslookup HOST [SERVER]"; exit 0; fi\n'
            'printf "Server: 192.168.2.1\\nAddress: 192.168.2.1#5554\\n\\n** server can\\047t find dus01.ps5.update.playstation.net: NXDOMAIN\\n"\n'
            'exit 1\n',
        )
        r_st_lan = self.run_ps5block("status-json")
        self.assertEqual(r_st_lan.returncode, 0, r_st_lan.stderr)
        st_lan = json.loads(r_st_lan.stdout)
        self.assertEqual(st_lan["work_mode"], "lan_minimal")
        self.assertEqual(st_lan["ipv6_check"]["overall"], "ok")
        self.assertNotIn("ip_mode_ipv6_lan", st_lan["warnings"])
        self.assertNotIn("l3_empty", st_lan["warnings"])

        # 3. preset online restores full 3-layer protection & upstream DNS forwarding (no local=/#/)
        (self.state_dir / "upd4").write_text("198.51.100.10\n", encoding="utf-8")
        r_on = self.run_ps5block(
            "preset",
            "online",
            extra_env=preset_env,
        )
        self.assertEqual(r_on.returncode, 0, r_on.stderr)
        self.assertIn("#ps5block", cron_file.read_text(encoding="utf-8"))
        dm_conf_on = self.run_ps5block("dns-forwarder-conf").stdout
        self.assertNotIn("local=/#/", dm_conf_on)
        self.assertIn("server=", dm_conf_on)
        st_on = json.loads(self.run_ps5block("status-json", "--fast").stdout)
        self.assertEqual(st_on["work_mode"], "online")

        # 3b. Offline refresh cooldown: when upd4 is empty and refresh.state is recent unreachable, do_apply must NOT spawn background nslookup storm
        (self.state_dir / "upd4").unlink(missing_ok=True)
        (self.state_dir / "upd6").unlink(missing_ok=True)
        (self.state_dir / "refresh.state").write_text(f"unreachable|{int(time.time())}|223.5.5.5\n", encoding="utf-8")
        cooldown_sentinel = self.base / "cooldown_ns.log"
        self.write_mock_bin(
            "nslookup",
            "#!/bin/sh\n"
            f'echo "$*" >> "{cooldown_sentinel}"\n'
            "exit 1\n",
        )
        r_cd = self.run_ps5block("apply", extra_env=preset_env)
        self.assertEqual(r_cd.returncode, 0, r_cd.stderr)
        time.sleep(0.2)
        self.assertFalse(cooldown_sentinel.exists(), "do_apply must skip background refresh during 5-min unreachable cooldown")

        # 4. Verify v2.4.0 LuCI / rpcd / ACL / Relapse non-blocking handoff contracts
        rpcd_src = (REPO_ROOT / "src/usr/libexec/rpcd/ps5block").read_text(encoding="utf-8")
        acl_data = json.loads((REPO_ROOT / "src/usr/share/rpcd/acl.d/luci-app-ps5block.json").read_text(encoding="utf-8"))
        luci_src = LUCI_MAIN_JS.read_text(encoding="utf-8")
        relapse_src = RELAPSE_JS.read_text(encoding="utf-8")
        self.assertIn('"preset": { "mode": "str" }', rpcd_src)
        self.assertIn("preset", acl_data["luci-app-ps5block"]["write"]["ubus"]["ps5block"])
        self.assertIn("method: 'preset'", luci_src)
        self.assertIn("renderPresetCard", luci_src)
        self.assertIn("Enable Pure LAN Minimal Mode", luci_src)
        self.assertIn("Enable Online Protection & Jailbreak", luci_src)
        self.assertIn("Pure LAN instant NXDOMAIN", luci_src)
        self.assertIn("Router uhttpd cert (reused)", luci_src)
        self.assertIn("fetch(dest, { mode: 'no-cors', cache: 'no-store' })", relapse_src)



if __name__ == "__main__":
    unittest.main()
