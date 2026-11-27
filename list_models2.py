import os, json, urllib.request
from forge import load_env
load_env()
r = urllib.request.Request(os.environ["FORGE_BASE_URL"].rstrip("/") + "/models", headers={"Authorization": "Bearer " + os.environ["FORGE_API_KEY"]})
for m in json.load(urllib.request.urlopen(r))["data"]:
    print(m["id"])
