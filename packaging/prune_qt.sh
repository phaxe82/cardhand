#!/usr/bin/env bash
#
# Strip Qt frameworks the app never uses from a built bundle. Cardhand is a
# QtCore/QtGui/QtWidgets app, but py2app bundles all of PySide6 — including a
# ~590 MB Chromium (QtWebEngineCore) and the entire QML/Quick/3D stack.
#
# This is a denylist: anything not named here is kept, so the load-bearing
# frameworks (QtCore, QtGui, QtWidgets, QtDBus, QtNetwork, QtPrintSupport,
# QtSvg, QtOpenGL, QtConcurrent, ...) survive. build_app.sh runs a launch
# smoke test after pruning so an over-aggressive cut can't ship.
#
# Usage:  packaging/prune_qt.sh [path/to/Cardhand.app]
#
set -euo pipefail

APP="${1:-dist/Cardhand.app}"
PYSIDE="$APP/Contents/Resources/lib/python3.12/PySide6"
LIB="$PYSIDE/Qt/lib"
[ -d "$LIB" ] || { echo "No Qt lib dir at $LIB" >&2; exit 1; }

DROP=(
  QtWebEngineCore QtWebEngineQuick QtWebEngineWidgets QtWebEngineQuickDelegatesQml
  QtWebChannel QtWebChannelQuick QtWebSockets QtWebView QtHttpServer
  QtQuick QtQuickControls2 QtQuickControls2Basic QtQuickControls2BasicStyleImpl
  QtQuickControls2Fusion QtQuickControls2FusionStyleImpl QtQuickControls2Imagine
  QtQuickControls2ImagineStyleImpl QtQuickControls2Impl QtQuickControls2Material
  QtQuickControls2MaterialStyleImpl QtQuickControls2Universal
  QtQuickControls2UniversalStyleImpl QtQuickControls2WindowStyleImpl
  QtQuickDialogs2 QtQuickDialogs2QuickImpl QtQuickDialogs2Utils QtQuickEffects
  QtQuickLayouts QtQuickParticles QtQuickShapes QtQuickTemplates2 QtQuickTest
  QtQuickTimeline QtQuickVectorImage QtQuickVectorImageGenerator QtQuickWidgets
  QtQml QtQmlCompiler QtQmlCore QtQmlLocalStorage QtQmlMeta QtQmlModels
  QtQmlNetwork QtQmlWorkerScript QtQmlXmlListModel
  Qt3DAnimation Qt3DCore Qt3DExtras Qt3DInput Qt3DLogic Qt3DQuick
  Qt3DQuickAnimation Qt3DQuickExtras Qt3DQuickInput Qt3DQuickLogic Qt3DQuickRender
  Qt3DQuickScene2D Qt3DRender
  QtQuick3D QtQuick3DAssetImport QtQuick3DAssetUtils QtQuick3DEffects
  QtQuick3DGlslParser QtQuick3DHelpers QtQuick3DHelpersImpl QtQuick3DIblBaker
  QtQuick3DParticleEffects QtQuick3DParticles QtQuick3DRuntimeRender
  QtQuick3DSpatialAudio QtQuick3DUtils QtQuick3DXr
  QtPdf QtPdfQuick QtPdfWidgets
  QtDesigner QtDesignerComponents QtUiTools QtHelp
  QtMultimedia QtMultimediaQuick QtMultimediaWidgets QtSpatialAudio
  QtCharts QtChartsQml QtDataVisualization QtDataVisualizationQml
  QtGraphs QtGraphsWidgets QtShaderTools
  QtSql QtTest QtBluetooth QtNfc QtPositioning QtPositioningQuick QtLocation
  QtSensors QtSensorsQuick QtSerialPort QtSerialBus QtRemoteObjects
  QtRemoteObjectsQml QtScxml QtScxmlQml QtStateMachine QtStateMachineQml
  QtNetworkAuth QtVirtualKeyboard QtTextToSpeech
)

before=$(du -sm "$APP" | cut -f1)
for name in "${DROP[@]}"; do
  rm -rf "$LIB/$name.framework"
  rm -f "$PYSIDE/$name.abi3.so" "$PYSIDE/$name.pyi"
done
# QML imports, WebEngine data/helper, and translations are all unused here.
rm -rf "$PYSIDE/Qt/qml" "$PYSIDE/Qt/translations" "$PYSIDE/Qt/resources" "$PYSIDE/Qt/libexec"
after=$(du -sm "$APP" | cut -f1)
echo "Pruned Qt: ${before} MB -> ${after} MB"
