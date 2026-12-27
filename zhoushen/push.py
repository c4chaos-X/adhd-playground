"""创新高并且网页发布好以后，给登记过的手机发一条推送。

推送里不带内容，只是把手机上的网页叫醒；通知文字由 site/sw.js 读最新的 shots.json 写出来。
只用 Python 标准库和系统自带的 openssl。两个私密值放在 GitHub Secrets，不进仓库：
  PUSH_KEY     签名用的私钥（PEM）
  PUSH_PHONES  登记过的手机通知码，每行一个
"""
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

SITE = "https://c4chaos-x.github.io/adhd-playground/zhoushen/"
# 只往各家手机和浏览器的官方推送服务器发
HOSTS = (".push.apple.com", "fcm.googleapis.com", ".push.services.mozilla.com", ".notify.windows.com")


def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def raw_signature(der):
    """openssl 给的是 DER 格式，推送服务器要的是两个 32 字节的数连在一起。"""
    out, i = b"", 2
    for _ in range(2):
        n = der[i + 1]
        out += der[i + 2:i + 2 + n].lstrip(b"\0").rjust(32, b"\0")
        i += 2 + n
    return out


def run(*args, data=None):
    return subprocess.run(["openssl", *args], input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout


def headers(endpoint, keyfile):
    u = urllib.parse.urlsplit(endpoint)
    claims = {"aud": f"{u.scheme}://{u.netloc}", "exp": int(time.time()) + 12 * 3600, "sub": SITE}
    head = b64(b'{"typ":"JWT","alg":"ES256"}') + "." + b64(json.dumps(claims).encode())
    sign = raw_signature(run("dgst", "-sha256", "-sign", keyfile, data=head.encode()))
    public = run("ec", "-in", keyfile, "-pubout", "-outform", "DER")[-65:]
    return {"Authorization": f"vapid t={head}.{b64(sign)}, k={b64(public)}", "TTL": "86400", "Urgency": "high",
            "Content-Length": "0"}


def allowed(endpoint):
    u = urllib.parse.urlsplit(endpoint)
    host = u.hostname or ""
    return u.scheme == "https" and any(host.endswith(h) if h[0] == "." else host == h for h in HOSTS)


def main():
    key, phones = os.environ.get("PUSH_KEY", "").strip(), os.environ.get("PUSH_PHONES", "").split()
    if not key or not phones:
        print("还没有登记手机，不发通知")
        return 0
    with tempfile.TemporaryDirectory() as d:
        keyfile = os.path.join(d, "key.pem")
        with open(os.open(keyfile, os.O_WRONLY | os.O_CREAT, 0o600), "w") as f:
            f.write(key + "\n")
        bad = 0
        for i, endpoint in enumerate(phones, 1):  # 日志是公开的，只写第几台，不写通知码
            if not allowed(endpoint):
                print(f"::warning::第 {i} 台手机的通知码不对")
                bad += 1
                continue
            for attempt in range(3):
                try:
                    req = urllib.request.Request(endpoint, data=b"", headers=headers(endpoint, keyfile), method="POST")
                    with urllib.request.urlopen(req, timeout=30) as r:
                        print(f"第 {i} 台手机：已发送（{r.status}）")
                    break
                except urllib.error.HTTPError as e:
                    if e.code in (404, 410):
                        print(f"::warning::第 {i} 台手机的通知已失效，要在网页上重新开启并登记")
                    elif e.code >= 500 and attempt < 2:
                        time.sleep(5)
                        continue
                    else:
                        print(f"::warning::第 {i} 台手机没发成（{e.code}）")
                    bad += 1
                    break
                except Exception as e:
                    if attempt < 2:
                        time.sleep(5)
                        continue
                    print(f"::warning::第 {i} 台手机没发成（{type(e).__name__}）")
                    bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
