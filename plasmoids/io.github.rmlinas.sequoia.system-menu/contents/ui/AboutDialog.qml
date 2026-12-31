// SPDX-FileCopyrightText: 2026 rmlinas
// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Window
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasma5support as PlasmaCore5
import QtCore

Window {
    id: window
    width: 530
    height: 335
    minimumWidth: 530
    maximumWidth: 530
    minimumHeight: 335
    maximumHeight: 335
    visible: true
    title: qsTr("About This System")
    color: Kirigami.Theme.backgroundColor
    flags: Qt.Dialog | Qt.WindowCloseButtonHint

    readonly property string screenSummary: Screen.width > 0 ? qsTr("%1 × %2").arg(Screen.width).arg(Screen.height) : qsTr("Unknown")

    PlasmaCore5.DataSource {
        id: executable
        engine: "executable"
        connectedSources: []
        onNewData: (sourceName, data) => {
            disconnectSource(sourceName);
        }
        function run(command) {
            connectSource(command);
        }
    }

    Shortcut {
        sequence: "Escape"
        onActivated: window.close()
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 28
        spacing: 30

        Item {
            Layout.preferredWidth: 120
            Layout.preferredHeight: 140
            Layout.alignment: Qt.AlignTop | Qt.AlignHCenter

            Kirigami.Icon {
                anchors.centerIn: parent
                width: 104
                height: 104
                source: "start-here-kde-plasma-symbolic"
                color: Kirigami.Theme.textColor
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 14

            ColumnLayout {
                spacing: 3

                Text {
                    text: qsTr("Sequoia for KDE Plasma")
                    color: Kirigami.Theme.textColor
                    font.pixelSize: 22
                    font.bold: true
                }

                Text {
                    text: qsTr("Unofficial, privacy-preserving desktop theme")
                    color: Kirigami.Theme.disabledTextColor
                    font.pixelSize: 13
                }
            }

            Rectangle {
                Layout.fillWidth: true
                height: 1
                color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.12)
            }

            GridLayout {
                columns: 2
                columnSpacing: 20
                rowSpacing: 8

                Text {
                    text: qsTr("Desktop")
                    color: Kirigami.Theme.disabledTextColor
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                }
                Text {
                    text: qsTr("KDE Plasma 6")
                    color: Kirigami.Theme.textColor
                    font.pixelSize: 13
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }

                Text {
                    text: qsTr("Platform")
                    color: Kirigami.Theme.disabledTextColor
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                }
                Text {
                    text: Qt.platform.os
                    color: Kirigami.Theme.textColor
                    font.pixelSize: 13
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }

                Text {
                    text: qsTr("Qt")
                    color: Kirigami.Theme.disabledTextColor
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                }
                Text {
                    text: Qt.version
                    color: Kirigami.Theme.textColor
                    font.pixelSize: 13
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }

                Text {
                    text: qsTr("Screen")
                    color: Kirigami.Theme.disabledTextColor
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                }
                Text {
                    text: window.screenSummary
                    color: Kirigami.Theme.textColor
                    font.pixelSize: 13
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }

                Text {
                    text: qsTr("Hardware")
                    color: Kirigami.Theme.disabledTextColor
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                }
                Text {
                    text: qsTr("Open KInfoCenter for detected details")
                    color: Kirigami.Theme.textColor
                    font.pixelSize: 13
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }
            }

            Item { Layout.fillHeight: true }

            RowLayout {
                Layout.alignment: Qt.AlignRight

                Rectangle {
                    id: moreInfoButton
                    width: 104
                    height: 28
                    radius: 14
                    color: moreInfoMouse.pressed ? Kirigami.Theme.highlightColor : (moreInfoMouse.containsMouse ? Kirigami.Theme.alternateBackgroundColor : Kirigami.Theme.backgroundColor)
                    border.width: 1
                    border.color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.16)
                    enabled: String(StandardPaths.findExecutable("kinfocenter")) !== ""

                    Text {
                        anchors.centerIn: parent
                        text: qsTr("More Info...")
                        color: Kirigami.Theme.textColor
                        font.pixelSize: 13
                        font.weight: Font.Medium
                    }

                    MouseArea {
                        id: moreInfoMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        enabled: parent.enabled
                        onClicked: {
                            executable.run("kinfocenter");
                            window.close();
                        }
                    }

                    Behavior on color { ColorAnimation { duration: 100 } }
                }
            }
        }
    }
}
