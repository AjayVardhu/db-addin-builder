"""Used by the "API index" workflow: get the API assemblies of each Revit year from NuGet, list their
public names with ApiIndex, and print everything packed as text lines ("API <base64>")."""
import base64
import io
import json
import lzma
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

YEARS = range(2021, 2028)
FEED = "https://api.nuget.org/v3-flatcontainer/nice3point.revit.api.%s/"


def get(url):
    with urllib.request.urlopen(url, timeout=120) as reply:
        return reply.read()


def main():
    text = []
    for year in YEARS:
        paths, used = [], ""
        for name in ("revitapi", "revitapiui"):
            versions = json.loads(get(FEED % name + "index.json"))["versions"]
            of_year = [v for v in versions if v.startswith("%d." % year) and "-" not in v]
            used = max(of_year, key=lambda v: [int(n) for n in v.split(".")])
            url = FEED % name + "%s/nice3point.revit.api.%s.%s.nupkg" % (used, name, used)
            with zipfile.ZipFile(io.BytesIO(get(url))) as package:
                inside = [n for n in package.namelist() if n.lower().endswith("/%s.dll" % name)]
                path = Path("dll-%d-%s.dll" % (year, name))
                path.write_bytes(package.read(inside[0]))
                paths.append(str(path))
        listing = subprocess.run(["dotnet", sys.argv[1]] + paths, check=True, capture_output=True).stdout.decode()
        print("%d: package %s, %d types, %d lines" % (year, used, listing.count("\nT\t") + 1, listing.count("\n")))
        text.append("Y\t%d\t%s\n%s" % (year, used, listing))
    packed = base64.b64encode(lzma.compress("".join(text).encode(), preset=9 | lzma.PRESET_EXTREME)).decode()
    for i in range(0, len(packed), 4000):
        print("API " + packed[i:i + 4000])


if __name__ == "__main__":
    main()
