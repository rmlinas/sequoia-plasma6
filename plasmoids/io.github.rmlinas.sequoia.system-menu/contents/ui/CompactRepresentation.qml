// SPDX-FileCopyrightText: 2026 rmlinas
// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasmoid

Item {
    id: compactRep

    Layout.minimumWidth: 28
    Layout.preferredWidth: 28
    Layout.fillHeight: true

    Rectangle {
        anchors.fill: parent
        anchors.topMargin: 2
        anchors.bottomMargin: 2
        anchors.leftMargin: 2
        anchors.rightMargin: 2
        radius: 5
        color: (systemArea.containsMouse || (systemMenu && systemMenu.visible)) ? Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.18) : "transparent"
        Behavior on color { ColorAnimation { duration: 100 } }
    }

    Kirigami.Icon {
        anchors.centerIn: parent
        width: 16
        height: 16
        source: "start-here-kde-plasma-symbolic"
        smooth: true
    }

    MouseArea {
        id: systemArea
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onPressed: mouse => {
            if (mouse.button === Qt.LeftButton) {
                root.toggleMenu(compactRep);
            }
        }
    }
}
