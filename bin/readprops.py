import configparser
import subprocess
import os
run_number = os.getenv('GITHUB_RUN_NUMBER', '0')
build_location = os.getenv('BUILD_LOCATION', 'local')

def readProps(prefsLoc):
    """Read the version of our project as a string"""

    config = configparser.RawConfigParser()
    config.read(prefsLoc)
    version = dict(config.items("VERSION"))
    number = "{}.{}.{}".format(version["major"], version["minor"], version["build"])
    # Optional release codename: full name on the short string, the brief form on the long one,
    # which must fit DeviceMetadata.firmware_version (17 chars).
    codename = version.get("codename", "")
    codenameTag = "-" + version["codename_short"] if version.get("codename_short") else ""
    verObj = dict(
        short=number + ("-" + codename if codename else ""),
        long="unset",
        deb="unset",
    )

    # Try to find current build SHA if if the workspace is clean.  This could fail if git is not installed
    try:
        # Pin abbreviation length to keep local builds and CI matching (avoid auto-shortening)
        sha = (
            subprocess.check_output(["git", "rev-parse", "--short=7", "HEAD"])
            .decode("utf-8")
            .strip()
        )
        isDirty = (
            subprocess.check_output(["git", "diff", "HEAD"]).decode("utf-8").strip()
        )
        suffix = sha
        # if isDirty:
        #     # short for 'dirty', we want to keep our verstrings source for protobuf reasons
        #     suffix = sha + "-d"
        verObj["long"] = "{}.{}{}".format(number, suffix, codenameTag)
        verObj["deb"] = "{}.{}~{}{}".format(number, run_number, build_location, sha)
    except:
        # print("Unexpected error:", sys.exc_info()[0])
        # traceback.print_exc()
        verObj["long"] = number + codenameTag
        verObj["deb"] = "{}.{}~{}".format(number, run_number, build_location)

    # print("firmware version " + verStr)
    return verObj


# print("path is" + ','.join(sys.path))