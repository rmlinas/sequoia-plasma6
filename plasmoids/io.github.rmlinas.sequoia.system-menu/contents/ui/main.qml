// SPDX-FileCopyrightText: 2026 rmlinas
// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.plasma5support as PlasmaCore5
import QtCore

PlasmoidItem {
    id: root

    readonly property bool inPanel: (Plasmoid.location === PlasmaCore.Types.TopEdge
        || Plasmoid.location === PlasmaCore.Types.RightEdge
        || Plasmoid.location === PlasmaCore.Types.BottomEdge
        || Plasmoid.location === PlasmaCore.Types.LeftEdge)
    property string actionError: ""

    Layout.minimumWidth: Kirigami.Units.iconSizes.smallMedium
    Layout.preferredWidth: Kirigami.Units.iconSizes.smallMedium
    Layout.fillHeight: true

    compactRepresentation: CompactRepresentation {}
    preferredRepresentation: compactRepresentation

    function commandAvailable(command) {
        return String(StandardPaths.findExecutable(command)) !== "";
    }

    function toggleMenu(visualParent) {
        if (systemMenu.visible) {
            systemMenu.close();
        } else {
            systemMenu.popup(visualParent, 0, visualParent.height);
        }
    }

    function showAbout() {
        systemMenu.close();
        if (aboutLoader.item) {
            aboutLoader.item.show();
        } else {
            aboutLoader.active = true;
        }
    }

    PlasmaCore5.DataSource {
        id: executable
        engine: "executable"
        connectedSources: []
        onNewData: (sourceName, data) => {
            disconnectSource(sourceName);
            var exitCode = data["exit code"];
            if (exitCode !== undefined && Number(exitCode) !== 0) {
                root.actionError = i18n("The requested system action is unavailable.");
                errorDialog.open();
            }
        }
        function exec(command) {
            connectSource(command);
        }
    }

    Loader {
        id: aboutLoader
        active: false
        source: "AboutDialog.qml"
        onLoaded: item.visible = true
    }

    QQC2.Dialog {
        id: errorDialog
        title: i18n("System action")
        standardButtons: QQC2.Dialog.Close
        QQC2.Label {
            text: root.actionError
            wrapMode: Text.WordWrap
            width: Math.max(implicitWidth, 320)
        }
    }

    QQC2.Menu {
        id: systemMenu

        QQC2.MenuItem {
            text: i18n("About This System")
            icon.name: "help-about"
            onTriggered: root.showAbout()
        }

        QQC2.MenuItem {
            text: i18n("System Profile...")
            icon.name: "hwinfo"
            enabled: root.commandAvailable("kinfocenter")
            onTriggered: executable.exec("kinfocenter")
        }

        QQC2.MenuSeparator {}

        QQC2.MenuItem {
            text: i18n("System Settings...")
            icon.name: "preferences-system"
            enabled: root.commandAvailable("systemsettings")
            onTriggered: executable.exec("systemsettings")
        }

        QQC2.MenuItem {
            text: i18n("App Store...")
            icon.name: "plasmagems"
            enabled: root.commandAvailable("plasma-discover")
            onTriggered: executable.exec("plasma-discover")
        }

        QQC2.MenuSeparator {}

        QQC2.MenuItem {
            text: i18n("Force Quit Applications...")
            icon.name: "process-stop"
            enabled: root.commandAvailable("plasma-systemmonitor")
            onTriggered: executable.exec("plasma-systemmonitor")
        }

        QQC2.MenuSeparator {}

        QQC2.MenuItem {
            text: i18n("Sleep")
            icon.name: "system-suspend"
            enabled: root.commandAvailable("systemctl")
            onTriggered: executable.exec("systemctl suspend")
        }

        QQC2.MenuItem {
            text: i18n("Restart...")
            icon.name: "system-reboot"
            enabled: root.commandAvailable("qdbus6")
            onTriggered: executable.exec("qdbus6 org.kde.Shutdown /Shutdown logoutAndReboot")
        }

        QQC2.MenuItem {
            text: i18n("Shut Down...")
            icon.name: "system-shutdown"
            enabled: root.commandAvailable("qdbus6")
            onTriggered: executable.exec("qdbus6 org.kde.Shutdown /Shutdown logoutAndShutdown")
        }

        QQC2.MenuSeparator {}

        QQC2.MenuItem {
            text: i18n("Lock Screen")
            icon.name: "system-lock-screen"
            enabled: root.commandAvailable("loginctl")
            onTriggered: executable.exec("loginctl lock-session")
        }

        QQC2.MenuItem {
            text: i18n("Log Out...")
            icon.name: "system-log-out"
            enabled: root.commandAvailable("qdbus6")
            onTriggered: executable.exec("qdbus6 org.kde.Shutdown /Shutdown logout")
        }
    }
}
