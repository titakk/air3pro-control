$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Sdk = "$env:LOCALAPPDATA\Android\Sdk"
$PlatformJar = "$Sdk\platforms\android-35\android.jar"
$BuildTools = "$Sdk\build-tools\35.0.0"
$JdkHome = "C:\Program Files\Microsoft\jdk-17.0.14.7-hotspot"
$JdkBin = "$JdkHome\bin"
$env:JAVA_HOME = $JdkHome
$env:PATH = "$JdkBin;$env:PATH"

$BuildDir = "$Root\build"
$GenDir = "$BuildDir\gen"
$ClsDir = "$BuildDir\classes"
$ResFlat = "$BuildDir\res.zip"
$UnalignedApk = "$BuildDir\unaligned.apk"
$AlignedApk = "$BuildDir\aligned.apk"
$OutApk = "$Root\vivo-tws-widget.apk"
$Keystore = "$Root\debug.keystore"

if (Test-Path $BuildDir) { Remove-Item -Recurse -Force $BuildDir }
New-Item -ItemType Directory -Force -Path $GenDir, $ClsDir | Out-Null

Write-Host "[1/5] Compiling resources with aapt2..."
& "$BuildTools\aapt2.exe" compile --dir "$Root\res" -o $ResFlat
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[2/5] Linking resources..."
& "$BuildTools\aapt2.exe" link -o $UnalignedApk -I $PlatformJar --manifest "$Root\AndroidManifest.xml" --java $GenDir -R $ResFlat --auto-add-overlay
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[3/5] Compiling Java sources..."
$JavaFiles = Get-ChildItem -Recurse -Filter *.java "$Root\src", $GenDir | ForEach-Object { $_.FullName }
& "$JdkBin\javac.exe" --release 11 -encoding UTF-8 -classpath $PlatformJar -d $ClsDir $JavaFiles
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[4/5] Converting to DEX with d8..."
$ClassFiles = Get-ChildItem -Recurse -Filter *.class $ClsDir | ForEach-Object { $_.FullName }
& "$BuildTools\d8.bat" --min-api 31 --lib $PlatformJar --output $BuildDir $ClassFiles
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

# Add classes.dex into unaligned.apk using jar/zip
Push-Location $BuildDir
& "$JdkBin\jar.exe" uf $UnalignedApk classes.dex
Pop-Location
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[5/5] Aligning and signing APK..."
& "$BuildTools\zipalign.exe" -f 4 $UnalignedApk $AlignedApk
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if (-not (Test-Path $Keystore)) {
    & "$JdkBin\keytool.exe" -genkeypair -v -keystore $Keystore -storepass android -alias androiddebugkey -keypass android -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=VivoTwsWidget,O=Local,C=CN" | Out-Null
}

& "$BuildTools\apksigner.bat" sign --ks $Keystore --ks-pass pass:android --key-pass pass:android --out $OutApk $AlignedApk
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "APK built successfully: $OutApk"
