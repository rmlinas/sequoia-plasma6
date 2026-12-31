// SPDX-FileCopyrightText: 2026 rmlinas
// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import QtCore
import Qt.labs.folderlistmodel

PlasmoidItem {
    id: root

    preferredRepresentation: compactRepresentation

    readonly property url downloadsFolderIcon: Qt.resolvedUrl("../icons/macos_downloads_folder.svg")
    function fileIcon(isDirectory, suffix) {
        if (isDirectory) {
            return "folder";
        }
        var icons = {
            "pdf": "application-pdf",
            "zip": "application-zip",
            "tar": "application-x-tar",
            "gz": "application-gzip",
            "png": "image-x-generic",
            "jpg": "image-x-generic",
            "jpeg": "image-x-generic",
            "gif": "image-x-generic",
            "svg": "image-x-generic",
            "mp3": "audio-x-generic",
            "wav": "audio-x-generic",
            "ogg": "audio-x-generic",
            "flac": "audio-x-generic",
            "mp4": "video-x-generic",
            "mkv": "video-x-generic",
            "avi": "video-x-generic",
            "py": "text-x-python",
            "js": "text-x-js",
            "sh": "application-x-shellscript",
            "cpp": "text-x-c++",
            "h": "text-x-c++"
        };
        return icons[String(suffix).toLowerCase()] || "text-x-generic";
    }

    readonly property url downloadsLocation: StandardPaths.writableLocation(StandardPaths.DownloadLocation)
    readonly property string downloadsFolderUrl: {
        var location = String(root.downloadsLocation);
        if (location.length === 0) {
            return "";
        }
        return location.indexOf("file://") === 0 ? location : encodeURI("file://" + location);
    }

    Plasmoid.onActivated: { root.expanded = !root.expanded }

    compactRepresentation: Item {
        id: compactRep
        Layout.preferredWidth: 46
        Layout.preferredHeight: 46
        Rectangle {
            anchors.fill: parent; anchors.margins: 3; radius: 8
            color: compactMouse.containsMouse || root.expanded ? Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.18) : "transparent"
            Behavior on color { ColorAnimation { duration: 120 } }
        }
        Kirigami.Icon {
            anchors.centerIn: parent; width: 38; height: 38; smooth: true
            source: root.downloadsFolderIcon
            scale: compactMouse.containsMouse ? 1.25 : 1.0
            Behavior on scale {
                NumberAnimation { duration: 130; easing.type: Easing.OutCubic }
            }
        }
        MouseArea {
            id: compactMouse; anchors.fill: parent; hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: root.expanded = !root.expanded
        }
    }

    fullRepresentation: Item {
        id: fullRep
        Layout.preferredWidth: 320; Layout.preferredHeight: 480
        Layout.minimumWidth: 320; Layout.minimumHeight: 480
        Layout.maximumWidth: 320; Layout.maximumHeight: 480

        Rectangle {
            anchors.fill: parent
            color: Qt.rgba(Kirigami.Theme.backgroundColor.r, Kirigami.Theme.backgroundColor.g, Kirigami.Theme.backgroundColor.b, 0.96)
            radius: 12
            border.width: 1; border.color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.14)

            ColumnLayout {
                anchors.fill: parent; anchors.margins: 12; spacing: 8

                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        text: "Downloads"
                        font.pixelSize: 15; font.weight: Font.Bold; color: Kirigami.Theme.textColor
                    }
                    Item { Layout.fillWidth: true }
                    Rectangle {
                        width: 80; height: 24; radius: 12
                        color: openMouse.containsMouse ? Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.2) : Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.1)
                        border.width: 1; border.color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.2)
                        Text {
                            anchors.centerIn: parent; text: "Open Downloads"
                            font.pixelSize: 11; color: Kirigami.Theme.textColor
                        }
                        MouseArea {
                            id: openMouse; anchors.fill: parent; hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            enabled: root.downloadsFolderUrl.length > 0
                            onClicked: Qt.openUrlExternally(root.downloadsFolderUrl)
                        }
                    }
                }

                Rectangle { Layout.fillWidth: true; height: 1; color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.1) }

                FolderListModel {
                    id: folderModel
                    folder: root.downloadsFolderUrl
                    showFiles: true; showDirs: true; showDotAndDotDot: false
                    sortField: FolderListModel.Time; sortReversed: true
                    nameFilters: ["*"]
                }

                ListView {
                    id: fileList
                    Layout.fillWidth: true; Layout.fillHeight: true
                    clip: true
                    model: root.downloadsFolderUrl.length > 0 && folderModel.status === FolderListModel.Ready ? folderModel : null
                    spacing: 2
                    QQC2.ScrollBar.vertical: QQC2.ScrollBar { policy: QQC2.ScrollBar.AsNeeded }

                    delegate: Rectangle {
                        width: fileList.width; height: 44; radius: 6
                        color: itemMouse.containsMouse ? Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.1) : "transparent"
                        RowLayout {
                            anchors.fill: parent; anchors.margins: 8; spacing: 10
                            Kirigami.Icon {
                                Layout.preferredWidth: 32; Layout.preferredHeight: 32
                                source: root.fileIcon(model.fileIsDir, model.fileSuffix); smooth: true
                            }
                            Text {
                                Layout.fillWidth: true
                                text: model.fileName || ""; textFormat: Text.PlainText
                                font.pixelSize: 13; color: Kirigami.Theme.textColor
                                elide: Text.ElideMiddle
                            }
                        }
                        MouseArea {
                            id: itemMouse; anchors.fill: parent; hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: Qt.openUrlExternally(model.fileUrl)
                        }
                    }

                    Text {
                        anchors.centerIn: parent
                        visible: folderModel.status === FolderListModel.Ready && folderModel.count === 0
                        text: i18n("Downloads folder is empty")
                        font.pixelSize: 13; color: Kirigami.Theme.disabledTextColor
                    }

                    Text {
                        anchors.centerIn: parent
                        visible: folderModel.status === FolderListModel.Error
                        text: i18n("The Downloads folder is unavailable")
                        font.pixelSize: 13; color: Kirigami.Theme.disabledTextColor
                    }
                }
            }
        }
    }
}
