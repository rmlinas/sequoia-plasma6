// SPDX-FileCopyrightText: 2026 rmlinas
// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root

    preferredRepresentation: fullRepresentation

    readonly property bool isVertical: Plasmoid.formFactor === PlasmaCore.Types.Vertical

    fullRepresentation: Item {
        id: container
        implicitWidth: root.isVertical ? 46 : 12
        implicitHeight: root.isVertical ? 12 : 46
        Layout.preferredWidth: implicitWidth
        Layout.preferredHeight: implicitHeight
        Layout.minimumWidth: implicitWidth
        Layout.minimumHeight: implicitHeight

        // Vertical panel -> Horizontal separator line
        Item {
            visible: root.isVertical
            anchors.centerIn: parent
            width: 32
            height: 2

            // Top highlight line
            Rectangle {
                width: parent.width
                height: 1
                y: 0
                color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.32)
            }

            // Bottom etched shadow
            Rectangle {
                width: parent.width
                height: 1
                y: 1
                color: Qt.rgba(Kirigami.Theme.backgroundColor.r, Kirigami.Theme.backgroundColor.g, Kirigami.Theme.backgroundColor.b, 0.45)
            }
        }

        // Horizontal panel -> Vertical separator line
        Item {
            visible: !root.isVertical
            anchors.centerIn: parent
            width: 2
            height: 32

            // Left highlight line
            Rectangle {
                width: 1
                height: parent.height
                x: 0
                color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.32)
            }

            // Right etched shadow
            Rectangle {
                width: 1
                height: parent.height
                x: 1
                color: Qt.rgba(Kirigami.Theme.backgroundColor.r, Kirigami.Theme.backgroundColor.g, Kirigami.Theme.backgroundColor.b, 0.45)
            }
        }
    }
}
