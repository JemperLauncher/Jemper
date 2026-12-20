import re
import uuid
import hashlib
import time

import mc_net

DEVICE_URL = "https://login.microsoftonline.com/consumers/oauth2/v2.0/devicecode"
TOKEN_URL = "https://login.microsoftonline.com/consumers/oauth2/v2.0/token"
XBL_URL = "https://user.auth.xboxlive.com/user/authenticate"
XSTS_URL = "https://xsts.auth.xboxlive.com/xsts/authorize"
MC_LOGIN_URL = "https://api.minecraftservices.com/authentication/login_with_xbox"
MC_PROFILE_URL = "https://api.minecraftservices.com/minecraft/profile"
SCOPE = "XboxLive.signin offline_access"

NAME_RE = re.compile(r"^[A-Za-z0-9_]{3,16}$")


def offline_uuid(name):
    h = bytearray(hashlib.md5(("OfflinePlayer:" + name).encode("utf-8")).digest())
    h[6] = (h[6] & 0x0F) | 0x30
    h[8] = (h[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(h)))


def make_offline(name):
    name = (name or "").strip()
    if not NAME_RE.match(name):
        raise ValueError("Nickname must be 3-16 letters, digits or underscore")
    return {"type": "offline", "name": name, "uuid": offline_uuid(name), "id": "offline:" + name.lower()}


def device_start(client_id):
    r = mc_net.post_form(DEVICE_URL, {"client_id": client_id, "scope": SCOPE})
    if "device_code" not in r:
        raise RuntimeError(r.get("error_description") or r.get("error") or "Device code request failed")
    return r


def device_poll(client_id, device_code):
    r = mc_net.post_form(TOKEN_URL, {"client_id": client_id, "device_code": device_code,
                                     "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
    if "access_token" in r:
        return {"status": "ok", "access_token": r["access_token"], "refresh_token": r.get("refresh_token", "")}
    err = r.get("error", "")
    if err in ("authorization_pending", "slow_down"):
        return {"status": "pending"}
    return {"status": "error", "error": r.get("error_description") or err or "failed"}


def refresh(client_id, refresh_token):
    r = mc_net.post_form(TOKEN_URL, {"client_id": client_id, "refresh_token": refresh_token,
                                     "grant_type": "refresh_token", "scope": SCOPE})
    if "access_token" not in r:
        raise RuntimeError(r.get("error_description") or r.get("error") or "Refresh failed")
    return r["access_token"], r.get("refresh_token", refresh_token)


def xbox_chain(ms_token):
    xbl = mc_net.get_json(XBL_URL, {
        "Properties": {"AuthMethod": "RPS", "SiteName": "user.auth.xboxlive.com", "RpsTicket": "d=" + ms_token},
        "RelyingParty": "http://auth.xboxlive.com", "TokenType": "JWT"}, {"Accept": "application/json"}, "POST")
    xtoken = xbl["Token"]
    uhs = xbl["DisplayClaims"]["xui"][0]["uhs"]
    try:
        xsts = mc_net.get_json(XSTS_URL, {
            "Properties": {"SandboxId": "RETAIL", "UserTokens": [xtoken]},
            "RelyingParty": "rp://api.minecraftservices.com/", "TokenType": "JWT"},
            {"Accept": "application/json"}, "POST")
    except Exception as e:
        raise RuntimeError(f"Xbox sign-in rejected: {e}")
    mc = mc_net.get_json(MC_LOGIN_URL, {"identityToken": f"XBL3.0 x={uhs};{xsts['Token']}"},
                         {"Accept": "application/json"}, "POST")
    return mc["access_token"], int(mc.get("expires_in", 86400))


def profile(mc_token):
    return mc_net.get_json(MC_PROFILE_URL, headers={"Authorization": "Bearer " + mc_token})


def login_from_ms(ms_token, refresh_token):
    mc_token, ttl = xbox_chain(ms_token)
    p = profile(mc_token)
    raw = p["id"]
    dashed = str(uuid.UUID(raw))
    return {"type": "microsoft", "name": p["name"], "uuid": dashed, "id": "ms:" + raw, "token": mc_token,
            "expires": int(time.time()) + ttl - 60, "refresh": refresh_token,
            "skins": p.get("skins", [])}


def ensure_fresh(account, client_id):
    if account["type"] != "microsoft":
        return account
    if account.get("token") and account.get("expires", 0) > time.time():
        return account
    if not client_id:
        raise RuntimeError("Microsoft Client ID is not set")
    ms, rt = refresh(client_id, account["refresh"])
    fresh = login_from_ms(ms, rt)
    fresh["id"] = account["id"]
    return fresh
