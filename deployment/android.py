"""Build the signed Android client with the Android SDK, JDK and ZXing."""
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
SDK=Path(os.environ.get("ANDROID_HOME") or Path(os.environ["LOCALAPPDATA"])/"Android/Sdk")
TOOLS=SDK/"build-tools/36.0.0"
API=SDK/"platforms/android-36/android.jar"
SRC=ROOT/"android"
OUT=ROOT/"releases/WOOD-Android.apk"
KEYS=ROOT/".wood/android-signing"
ZXING="8d8064c1636fdaef7189dd9055c7d59950a8940a12f2293956446ec3c109fd82"


def run(*args,env=None):
    subprocess.run(list(map(str,args)),check=True,env=env)


def build(tmp):
    gradle=Path.home()/".gradle"
    cache=gradle/"caches/modules-2/files-2.1/com.google.zxing/core/3.5.3"
    zxing=Path(os.environ["ZXING_JAR"]) if "ZXING_JAR" in os.environ else next(cache.glob("*/core-3.5.3.jar"))
    if hashlib.sha256(zxing.read_bytes()).hexdigest()!=ZXING:
        raise ValueError("Expected ZXing core 3.5.3")
    assets=tmp/"assets"
    shutil.copytree(SRC/"assets",assets)
    run("npm.cmd","--prefix",ROOT/"frontend","run","build","--","--outDir",assets/"workspace","--logLevel","warn")
    drawable=tmp/"res/drawable"
    drawable.mkdir(parents=True)
    public=ROOT/"frontend/public"
    shutil.copy(public/"wood-192.png",drawable/"wood.png")
    shutil.copy(public/"wood.png",assets)
    mipmap=tmp/"res/mipmap-anydpi-v26"
    mipmap.mkdir(parents=True)
    adaptive='<?xml version="1.0" encoding="utf-8"?>\n<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android"><background android:drawable="@color/ic_launcher_background"/><foreground android:drawable="@drawable/ic_launcher_foreground"/></adaptive-icon>\n'
    (mipmap/"ic_launcher.xml").write_text(adaptive,encoding="utf-8")
    (mipmap/"ic_launcher_round.xml").write_text(adaptive,encoding="utf-8")
    values=tmp/"res/values"
    values.mkdir(parents=True,exist_ok=True)
    (values/"colors.xml").write_text('<?xml version="1.0" encoding="utf-8"?>\n<resources><color name="ic_launcher_background">#272044</color></resources>\n',encoding="utf-8")
    xxxhdpi=tmp/"res/drawable-xxxhdpi"
    xxxhdpi.mkdir(parents=True,exist_ok=True)
    shutil.copy(SRC/"icon-src/ic_launcher_foreground.png",xxxhdpi/"ic_launcher_foreground.png")
    shutil.copy(public/"doctor.png",assets)
    modules=ROOT/"frontend/node_modules"
    run(modules/"@esbuild/win32-x64/esbuild.exe",ROOT/"frontend/mobile-check.js","--bundle","--minify",
        "--outfile="+str(assets/"check.js"))
    for package in ("common","highlight","lr","javascript","python","json","html","css"):
        shutil.copy(modules/"@lezer"/package/"LICENSE",assets/f"lezer-{package}-license.txt")
    shutil.copy(public/"lake-mobile.png",assets/"lake.png")
    for family,name in [("fraunces","book"),("dm-sans","dm")]:
        folder=ROOT/"frontend/node_modules/@fontsource-variable"/family
        shutil.copy(folder/"files"/f"{family}-latin-wght-normal.woff2",assets/f"{name}.woff2")
        shutil.copy(folder/"LICENSE",assets/f"{name}-license.txt")
    license_path=next((gradle/"wrapper/dists").glob("gradle-*/*/gradle-*/LICENSE"))
    license=license_path.read_text("utf8")
    assert "Apache License" in license and "END OF TERMS AND CONDITIONS" in license
    (assets/"zxing-license.txt").write_text("ZXing Core 3.5.3 · ZXing authors\n"+license,"utf8")
    classes=tmp/"classes"
    classes.mkdir()
    run("javac","-encoding","UTF-8","--release","8","-classpath",os.pathsep.join(map(str,[API,zxing])),
        "-d",classes,*SRC.glob("*.java"))
    run("jar","cf",tmp/"app.jar","-C",classes,".")
    run("java","-Xmx512m","-cp",TOOLS/"lib/d8.jar","com.android.tools.r8.D8","--release",
        "--lib",API,"--min-api","26","--output",tmp,tmp/"app.jar",zxing)
    run(TOOLS/"aapt2.exe","compile","--dir",tmp/"res","-o",tmp/"res.zip")
    run(TOOLS/"aapt2.exe","link","-o",tmp/"unsigned.apk","--manifest",SRC/"AndroidManifest.xml",
        "-I",API,"-A",assets,tmp/"res.zip")
    with ZipFile(tmp/"unsigned.apk","a") as apk:
        apk.write(tmp/"classes.dex","classes.dex")
    run(TOOLS/"zipalign.exe","-f","4",tmp/"unsigned.apk",tmp/"aligned.apk")
    KEYS.mkdir(parents=True,exist_ok=True)
    key=KEYS/"wood.p12"
    pw=KEYS/"password"
    if not key.exists() and not pw.exists():
        pw.write_text(secrets.token_urlsafe(36),"ascii")
    env={**os.environ,"WOOD_SIGN_PASSWORD":pw.read_text("ascii")}
    if not key.exists():
        run("keytool","-genkeypair","-storetype","PKCS12","-keystore",key,"-alias","wood",
            "-storepass:env","WOOD_SIGN_PASSWORD","-keyalg","RSA","-keysize","3072",
            "-validity","10000","-dname","CN=WOOD Personal Android",env=env)
    signer=TOOLS/"lib/apksigner.jar"
    run("java","-jar",signer,"sign","--ks",key,"--ks-pass","env:WOOD_SIGN_PASSWORD",
        "--out",tmp/"signed.apk",tmp/"aligned.apk",env=env)
    run("java","-jar",signer,"verify","--verbose",tmp/"signed.apk")
    OUT.parent.mkdir(exist_ok=True)
    shutil.copyfile(tmp/"signed.apk",OUT)
    print(OUT,OUT.stat().st_size,"bytes")


if __name__=="__main__":
    with TemporaryDirectory() as tmp:
        build(Path(tmp))
