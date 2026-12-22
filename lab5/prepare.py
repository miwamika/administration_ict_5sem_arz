"""Generate local credentials; never commit .env or local/."""
from pathlib import Path
import json
import secrets
import subprocess

root = Path(__file__).resolve().parent
local = root / "local"
certs = local / "certs"
certs.mkdir(parents=True, exist_ok=True)
(local / "static-runner").mkdir(exist_ok=True)
env_file = root / ".env"
names = ("KC_ADMIN_PASSWORD", "GITLAB_ROOT_PASSWORD", "GRAFANA_ADMIN_PASSWORD",
         "GITLAB_OIDC_SECRET", "GRAFANA_OIDC_SECRET", "DEMO_PASSWORD")
if env_file.exists():
    env = dict(s.split("=", 1) for s in env_file.read_text().splitlines() if "=" in s)
    if not all(name in env for name in names):
        raise SystemExit("Existing .env does not contain all 6 local values")
else:
    env = {name: secrets.token_urlsafe(27) for name in names}
    env_file.write_text("".join(f"{key}={value}\n" for key,value in env.items()))
    try:
        env_file.chmod(0o600)
    except OSError:
        pass

def client(name, url, callback, secret):
    return {"clientId":name,"enabled":True,"protocol":"openid-connect",
            "publicClient":False,"secret":secret,"standardFlowEnabled":True,
            "directAccessGrantsEnabled":False,"redirectUris":[url+callback],
            "webOrigins":[url],"rootUrl":url}

realm = {
    "realm":"team","enabled":True,"registrationAllowed":False,
    "loginWithEmailAllowed":True,
    "clients":[client("gitlab","https://gitlab.lab.test",
                      "/users/auth/openid_connect/callback",env["GITLAB_OIDC_SECRET"]),
               client("grafana","http://grafana.lab.test:3000",
                      "/login/generic_oauth",env["GRAFANA_OIDC_SECRET"])],
    "users":[{"username":"demo","enabled":True,"emailVerified":True,
              "firstName":"Demo","lastName":"User","email":"demo@example.test",
              "credentials":[{"type":"password","value":env["DEMO_PASSWORD"],"temporary":False}]}]
}
(local / "realm.json").write_text(json.dumps(realm,indent=2))
if not (certs / "lab.crt").exists():
    subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes",
                   "-keyout",str(certs/"lab.key"),"-out",str(certs/"lab.crt"),
                   "-days","30","-subj","/CN=gitlab.lab.test",
                   "-addext","subjectAltName=DNS:gitlab.lab.test"],check=True)
if not (certs / "sso.crt").exists():
    subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes",
                   "-keyout",str(certs/"sso.key"),"-out",str(certs/"sso.crt"),
                   "-days","30","-subj","/CN=sso.lab.test",
                   "-addext","subjectAltName=DNS:sso.lab.test"],check=True)
print("Local configuration generated. Credentials are in .env (do not screenshot or commit).")
