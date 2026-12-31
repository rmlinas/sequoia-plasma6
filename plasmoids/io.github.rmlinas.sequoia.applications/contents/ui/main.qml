// SPDX-FileCopyrightText: 2026 rmlinas
// SPDX-License-Identifier: GPL-3.0-or-later
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import org.kde.kirigami as Kirigami
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.plasma.components as PlasmaComponents
import org.kde.plasma.plasma5support as PlasmaCore5
import QtCore

PlasmoidItem {
    id: root

    preferredRepresentation: compactRepresentation

    property string viewMode: Plasmoid.configuration.viewMode || "list2"
    property bool inUtilities: false
    property string searchText: ""

    readonly property int availableWidth: {
        var containment = Plasmoid.containment;
        if (containment && containment.screenGeometry && containment.screenGeometry.width > 0) {
            return containment.screenGeometry.width;
        }
        return 1280;
    }
    readonly property int availableHeight: {
        var containment = Plasmoid.containment;
        if (containment && containment.screenGeometry && containment.screenGeometry.height > 0) {
            return containment.screenGeometry.height;
        }
        return 800;
    }

    // Dynamic width and height according to view mode so that all apps fit with ZERO scrolling when possible
    readonly property int targetWidth: {
        var base = viewMode === "list1" ? 320 : (viewMode === "grid" ? 640 : 620);
        return Math.max(160, Math.min(base, availableWidth - 24));
    }

    readonly property int targetHeight: {
        var base = viewMode === "list1" ? 900 : (viewMode === "grid" ? 600 : 710);
        return Math.max(240, Math.min(base, availableHeight - 24));
    }

    property var discoveredApps: []
    property bool discoveryFinished: false
    property bool discoveryRunning: false
    property bool discoveryRefreshPending: false
    property string discoveryError: ""
    property string activeSource: ""
    readonly property url applicationsFolderIcon: Qt.resolvedUrl("../icons/macos_applications_folder.svg")
    readonly property string applicationsFolderUrl: {
        var locations = StandardPaths.standardLocations(StandardPaths.ApplicationsLocation);
        if (locations.length === 0) {
            return "";
        }
        var location = String(locations[0]);
        return location.indexOf("file://") === 0 ? location : encodeURI("file://" + location);
    }
    readonly property string driverPath: {
        var url = Qt.resolvedUrl("../scripts/app_driver.py").toString();
        return url.indexOf("file://") === 0 ? decodeURIComponent(url.substring(7)) : url;
    }
    readonly property string driverCommand: "python3 " + shellQuote(driverPath)
    readonly property string discoverSource: driverCommand + " discover"

    function shellQuote(value) {
        return "'" + String(value).split("'").join("'\\''") + "'";
    }

    function validToken(token) {
        if (typeof token !== "string" || token.length !== 64) {
            return false;
        }
        for (var i = 0; i < token.length; i++) {
            if ("0123456789abcdef".indexOf(token[i]) === -1) {
                return false;
            }
        }
        return true;
    }

    function invalidateDiscovery() {
        root.discoveryFinished = false;
        root.discoveredApps = [];
        root.discoveryError = "";
    }

    function discoverApplications(force) {
        if (force) {
            root.discoveryRefreshPending = true;
        }
        if (root.discoveryRunning || (!force && root.discoveryFinished)) {
            return;
        }
        root.discoveryRefreshPending = false;
        root.invalidateDiscovery();
        executable.discover();
    }

    function launchApplication(app) {
        if (app.isFolder) {
            root.inUtilities = true;
            root.searchText = "";
            return;
        }
        root.expanded = false;
        root.discoveryError = "";
        executable.launch(app.token);
    }

    PlasmaCore5.DataSource {
        id: executable
        engine: "executable"
        connectedSources: []
        onNewData: (sourceName, data) => {
            if (sourceName !== root.activeSource) {
                return;
            }
            disconnectSource(sourceName);
            var isDiscovery = sourceName === root.discoverSource;
            var output = data["stdout"] !== undefined ? data["stdout"] : data["data"];
            if (output instanceof Array) {
                output = output.join("\n");
            }
            var exitCode = data["exit code"] !== undefined ? Number(data["exit code"]) : 0;
            root.activeSource = "";
            if (isDiscovery) {
                root.discoveryRunning = false;
                if (exitCode !== 0) {
                    root.discoveryError = i18n("Application discovery failed. Install Python 3 and check the application package.");
                } else {
                    try {
                        var parsed = JSON.parse(String(output));
                        if (!parsed || !Array.isArray(parsed.apps)) {
                            throw new Error("Invalid applications response");
                        }
                        root.discoveredApps = parsed.apps;
                        root.discoveryFinished = true;
                        root.discoveryError = "";
                    } catch (error) {
                        root.discoveryError = i18n("Application discovery returned invalid data.");
                    }
                }
                if (root.discoveryRefreshPending) {
                    root.discoverApplications(true);
                }
            } else if (exitCode !== 0) {
                root.discoveryError = i18n("The application could not be launched.");
            }
        }
        function discover() {
            root.discoveryRunning = true;
            root.discoveryError = "";
            root.activeSource = root.discoverSource;
            connectSource(root.activeSource);
        }
        function launch(token) {
            if (!root.validToken(token)) {
                root.discoveryError = i18n("Invalid application identifier.");
                return;
            }
            root.activeSource = root.driverCommand + " launch " + token;
            connectSource(root.activeSource);
        }
    }

    readonly property var utilitiesApps: {
        var result = [];
        for (var i = 0; i < root.discoveredApps.length; i++) {
            var app = root.discoveredApps[i];
            var categories = app.categories || [];
            if (categories.indexOf("System") !== -1 || categories.indexOf("Settings") !== -1 || categories.indexOf("Utility") !== -1) {
                result.push(app);
            }
        }
        return result;
    }

    readonly property var allApps: {
        var result = root.discoveredApps.slice(0);
        if (root.utilitiesApps.length > 0) {
            result.push({
                "name": i18n("Utilities"),
                "icon": root.applicationsFolderIcon,
                "isFolder": true,
                "items": root.utilitiesApps
            });
        }
        return result;
    }

    readonly property var currentList: {
        var base = inUtilities ? utilitiesApps : allApps;
        if (!searchText || searchText.trim() === "") {
            return base;
        }
        var q = searchText.trim().toLowerCase();
        var res = [];
        for (var i = 0; i < base.length; i++) {
            var haystack = (base[i].name + " " + (base[i].keywords || "")).toLowerCase();
            if (haystack.indexOf(q) !== -1) {
                res.push(base[i]);
            }
        }
        return res;
    }

    Component.onCompleted: root.discoverApplications(true)
    onExpandedChanged: {
        if (root.expanded) {
            root.discoverApplications(true);
        }
    }

    Plasmoid.onActivated: {
        root.inUtilities = false;
        root.searchText = "";
        root.expanded = !root.expanded;
        if (root.expanded) {
            root.discoverApplications(true);
        }
    }

    compactRepresentation: Item {
        id: compactRep
        Layout.preferredWidth: 46
        Layout.preferredHeight: 46

        Rectangle {
            anchors.fill: parent
            anchors.margins: 3
            radius: 8
            color: compactMouse.containsMouse || root.expanded ? Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.18) : "transparent"
            Behavior on color { ColorAnimation { duration: 120 } }
        }

        Kirigami.Icon {
            anchors.centerIn: parent
            width: 38
            height: 38
            source: root.applicationsFolderIcon
            smooth: true
            scale: compactMouse.containsMouse ? 1.25 : 1.0
            Behavior on scale {
                NumberAnimation { duration: 130; easing.type: Easing.OutCubic }
            }
        }

        MouseArea {
            id: compactMouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: {
                root.inUtilities = false;
                root.searchText = "";
                root.expanded = !root.expanded;
            }
        }
    }

    fullRepresentation: Item {
        id: fullRep
        Layout.preferredWidth: root.targetWidth
        Layout.preferredHeight: root.targetHeight
        Layout.minimumWidth: root.targetWidth
        Layout.minimumHeight: root.targetHeight
        Layout.maximumWidth: root.targetWidth
        Layout.maximumHeight: root.targetHeight

        ColumnLayout {
            anchors.fill: parent
            anchors.margins: 10
            spacing: 8

            // Header Bar
            RowLayout {
                Layout.fillWidth: true
                Layout.preferredHeight: 36
                spacing: 10

                // Back button if inside Utilities
                Rectangle {
                    visible: root.inUtilities
                    Layout.preferredWidth: backLayout.implicitWidth + 14
                    Layout.preferredHeight: 30
                    radius: 7
                    color: backMouse.containsMouse ? Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.18) : Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.08)

                    RowLayout {
                        id: backLayout
                        anchors.centerIn: parent
                        spacing: 6

                        PlasmaComponents.Label {
                            text: "‹"
                            color: Kirigami.Theme.highlightColor
                            font { pixelSize: 18; weight: Font.Bold }
                        }

                        PlasmaComponents.Label {
                            text: "Applications"
                            color: Kirigami.Theme.textColor
                            font { pixelSize: 14; weight: Font.Medium }
                        }
                    }

                    MouseArea {
                        id: backMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: {
                            root.inUtilities = false;
                        }
                    }
                }

                // Title Icon & Label
                RowLayout {
                    visible: !root.inUtilities
                    spacing: 8

                    Kirigami.Icon {
                        Layout.preferredWidth: 24
                        Layout.preferredHeight: 24
                        source: root.applicationsFolderIcon
                    }

                    PlasmaComponents.Label {
                        text: "Applications"
                        color: Kirigami.Theme.textColor
                        font {
                            pixelSize: 16
                            weight: Font.Bold
                        }
                    }
                }

                // Utilities Title
                PlasmaComponents.Label {
                    visible: root.inUtilities
                    text: "Utilities"
                    color: Kirigami.Theme.textColor
                    font {
                        pixelSize: 16
                        weight: Font.Bold
                    }
                }

                Item { Layout.fillWidth: true }

                // Search Filter Pill
                Rectangle {
                    Layout.preferredWidth: searchInput.activeFocus || root.searchText.length > 0 ? 150 : 90
                    Layout.preferredHeight: 28
                    radius: 14
                    color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.1)
                    border.color: searchInput.activeFocus ? Kirigami.Theme.highlightColor : Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.15)
                    border.width: 1
                    Behavior on Layout.preferredWidth { NumberAnimation { duration: 150 } }

                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 8
                        anchors.rightMargin: 8
                        spacing: 6

                        PlasmaComponents.Label {
                            text: "🔍"
                            font.pixelSize: 11
                            opacity: 0.7
                        }

                        TextInput {
                            id: searchInput
                            Layout.fillWidth: true
                            text: root.searchText
                            color: Kirigami.Theme.textColor
                            font { pixelSize: 13 }
                            onTextChanged: root.searchText = text

                            Text {
                                text: i18n("Search")
                                visible: !searchInput.text && !searchInput.activeFocus
                                color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.45)
                                font { pixelSize: 13 }
                            }
                        }

                        // Clear Button
                        Text {
                            visible: root.searchText.length > 0
                            text: "×"
                            color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.6)
                            font { pixelSize: 14; weight: Font.Bold }
                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    searchInput.text = "";
                                    root.searchText = "";
                                    searchInput.forceActiveFocus();
                                }
                            }
                        }
                    }
                }

                // View Mode Switcher: ☷ 2-Col | ☰ 1-Col | ⊞ Grid
                Rectangle {
                    Layout.preferredWidth: 96
                    Layout.preferredHeight: 28
                    radius: 7
                    color: Qt.rgba(Kirigami.Theme.backgroundColor.r, Kirigami.Theme.backgroundColor.g, Kirigami.Theme.backgroundColor.b, 0.3)
                    border.color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.15)
                    border.width: 1

                    RowLayout {
                        anchors.fill: parent
                        spacing: 0

                        // 2-Col Button
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            radius: 6
                            color: root.viewMode === "list2" ? Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.25) : (btn2ColMouse.containsMouse ? Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.1) : "transparent")
                            PlasmaComponents.Label {
                                anchors.centerIn: parent
                                text: "☷"
                                font { pixelSize: 14; weight: Font.Bold }
                                color: Kirigami.Theme.textColor
                            }
                            MouseArea {
                                id: btn2ColMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    root.viewMode = "list2";
                                    Plasmoid.configuration.viewMode = "list2";
                                }
                            }
                        }

                        // 1-Col Button
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            radius: 6
                            color: root.viewMode === "list1" ? Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.25) : (btn1ColMouse.containsMouse ? Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.1) : "transparent")
                            PlasmaComponents.Label {
                                anchors.centerIn: parent
                                text: "☰"
                                font { pixelSize: 14; weight: Font.Bold }
                                color: Kirigami.Theme.textColor
                            }
                            MouseArea {
                                id: btn1ColMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    root.viewMode = "list1";
                                    Plasmoid.configuration.viewMode = "list1";
                                }
                            }
                        }

                        // Grid Button
                        Rectangle {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            radius: 6
                            color: root.viewMode === "grid" ? Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.25) : (btnGridMouse.containsMouse ? Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.1) : "transparent")
                            PlasmaComponents.Label {
                                anchors.centerIn: parent
                                text: "⊞"
                                font { pixelSize: 14; weight: Font.Bold }
                                color: Kirigami.Theme.textColor
                            }
                            MouseArea {
                                id: btnGridMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    root.viewMode = "grid";
                                    Plasmoid.configuration.viewMode = "grid";
                                }
                            }
                        }
                    }
                }
            }

            // Separator
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.12)
            }

            Kirigami.InlineMessage {
                visible: root.discoveryRunning || root.discoveryError.length > 0
                Layout.fillWidth: true
                type: root.discoveryError.length > 0 ? Kirigami.MessageType.Error : Kirigami.MessageType.Information
                text: root.discoveryError.length > 0 ? root.discoveryError : i18n("Scanning installed applications…")
            }

            // CONTENT AREA (Fits everything with ZERO scrolling when possible)
            Flickable {
                id: contentFlick
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                contentWidth: width
                contentHeight: {
                    var count = root.currentList.length;
                    var required = height;
                    if (root.viewMode === "list1") {
                        required = Math.max(required, count * 24 + 20);
                    } else if (root.viewMode === "grid") {
                        var columns = Math.max(1, Math.floor(contentFlick.width / 100));
                        required = Math.max(required, Math.ceil(count / columns) * 84 + 20);
                    } else {
                        required = Math.max(required, Math.ceil(count / 2) * 33 + 20);
                    }
                    return required;
                }
                ScrollBar.vertical: QQC2.ScrollBar { policy: QQC2.ScrollBar.AsNeeded }

                Item {
                    width: contentFlick.width
                    height: contentFlick.contentHeight

                // VIEW MODE 1: 2-COLUMN LIST (Large font, balanced, zero scrolling)
                RowLayout {
                    visible: root.viewMode === "list2"
                    anchors.fill: parent
                    spacing: 12

                    // Left Column
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        spacing: 2

                        Repeater {
                            model: {
                                var list = root.currentList;
                                var mid = Math.ceil(list.length / 2);
                                return list.slice(0, mid);
                            }

                            delegate: Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 31
                                radius: 6
                                color: leftColMouse.containsMouse ? Kirigami.Theme.highlightColor : "transparent"

                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 8
                                    anchors.rightMargin: 8
                                    spacing: 10

                                    Kirigami.Icon {
                                        Layout.preferredWidth: 24
                                        Layout.preferredHeight: 24
                                        source: modelData.icon || "application-x-executable"
                                        smooth: true
                                    }

                                    PlasmaComponents.Label {
                                        Layout.fillWidth: true
                                        text: modelData.name
                                        elide: Text.ElideRight
                                        color: Kirigami.Theme.textColor
                                        font {
                                            pixelSize: 14
                                            weight: leftColMouse.containsMouse ? Font.DemiBold : Font.Normal
                                        }
                                    }

                                    PlasmaComponents.Label {
                                        visible: !!modelData.isFolder
                                        text: "›"
                                        color: leftColMouse.containsMouse ? Kirigami.Theme.textColor : Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.5)
                                        font { pixelSize: 16; weight: Font.Bold }
                                    }
                                }

                                MouseArea {
                                    id: leftColMouse
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        if (modelData.isFolder) {
                                            root.inUtilities = true;
                                        } else {
                                            root.expanded = false;
                                            root.launchApplication(modelData);
                                        }
                                    }
                                }
                            }
                        }

                        Item { Layout.fillHeight: true }
                    }

                    // Vertical Divider between columns
                    Rectangle {
                        Layout.preferredWidth: 1
                        Layout.fillHeight: true
                        color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.08)
                    }

                    // Right Column
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        spacing: 2

                        Repeater {
                            model: {
                                var list = root.currentList;
                                var mid = Math.ceil(list.length / 2);
                                return list.slice(mid);
                            }

                            delegate: Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: 31
                                radius: 6
                                color: rightColMouse.containsMouse ? Kirigami.Theme.highlightColor : "transparent"

                                RowLayout {
                                    anchors.fill: parent
                                    anchors.leftMargin: 8
                                    anchors.rightMargin: 8
                                    spacing: 10

                                    Kirigami.Icon {
                                        Layout.preferredWidth: 24
                                        Layout.preferredHeight: 24
                                        source: modelData.icon || "application-x-executable"
                                        smooth: true
                                    }

                                    PlasmaComponents.Label {
                                        Layout.fillWidth: true
                                        text: modelData.name
                                        elide: Text.ElideRight
                                        color: Kirigami.Theme.textColor
                                        font {
                                            pixelSize: 14
                                            weight: rightColMouse.containsMouse ? Font.DemiBold : Font.Normal
                                        }
                                    }

                                    PlasmaComponents.Label {
                                        visible: !!modelData.isFolder
                                        text: "›"
                                        color: rightColMouse.containsMouse ? Kirigami.Theme.textColor : Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.5)
                                        font { pixelSize: 16; weight: Font.Bold }
                                    }
                                }

                                MouseArea {
                                    id: rightColMouse
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        if (modelData.isFolder) {
                                            root.inUtilities = true;
                                        } else {
                                            root.expanded = false;
                                            root.launchApplication(modelData);
                                        }
                                    }
                                }
                            }
                        }

                        Item { Layout.fillHeight: true }
                    }
                }

                // VIEW MODE 2: 1-COLUMN LIST
                ColumnLayout {
                    visible: root.viewMode === "list1"
                    anchors.fill: parent
                    spacing: 1

                    Repeater {
                        model: root.currentList

                        delegate: Rectangle {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 23
                            radius: 5
                            color: singleColMouse.containsMouse ? Kirigami.Theme.highlightColor : "transparent"

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: 8
                                anchors.rightMargin: 8
                                spacing: 8

                                Kirigami.Icon {
                                    Layout.preferredWidth: 19
                                    Layout.preferredHeight: 19
                                    source: modelData.icon || "application-x-executable"
                                    smooth: true
                                }

                                PlasmaComponents.Label {
                                    Layout.fillWidth: true
                                    text: modelData.name
                                    elide: Text.ElideRight
                                    color: Kirigami.Theme.textColor
                                    font {
                                        pixelSize: 13
                                        weight: singleColMouse.containsMouse ? Font.DemiBold : Font.Normal
                                    }
                                }

                                PlasmaComponents.Label {
                                    visible: !!modelData.isFolder
                                    text: "›"
                                    color: singleColMouse.containsMouse ? Kirigami.Theme.textColor : Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.5)
                                    font { pixelSize: 14; weight: Font.Bold }
                                }
                            }

                            MouseArea {
                                id: singleColMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: {
                                    if (modelData.isFolder) {
                                        root.inUtilities = true;
                                    } else {
                                        root.expanded = false;
                                        root.launchApplication(modelData);
                                    }
                                }
                            }
                        }
                    }

                    Item { Layout.fillHeight: true }
                }

                // VIEW MODE 3: GRID (macOS Dock Grid view, 6 columns)
                GridView {
                    id: gridView
                    visible: root.viewMode === "grid"
                    anchors.fill: parent
                    cellWidth: 100
                    cellHeight: 84
                    model: root.currentList
                    interactive: false // Zero scrolling needed

                    delegate: Rectangle {
                        width: gridView.cellWidth
                        height: gridView.cellHeight
                        radius: 8
                        color: gridMouse.containsMouse ? Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.18) : "transparent"

                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 4
                            spacing: 4

                            Kirigami.Icon {
                                Layout.alignment: Qt.AlignHCenter
                                Layout.preferredWidth: 46
                                Layout.preferredHeight: 46
                                source: modelData.icon || "application-x-executable"
                                smooth: true
                            }

                            PlasmaComponents.Label {
                                Layout.fillWidth: true
                                text: modelData.name
                                horizontalAlignment: Text.AlignHCenter
                                elide: Text.ElideRight
                                color: Kirigami.Theme.textColor
                                font {
                                    pixelSize: 12
                                    weight: Font.Medium
                                }
                            }
                        }

                        MouseArea {
                            id: gridMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                if (modelData.isFolder) {
                                    root.inUtilities = true;
                                } else {
                                    root.expanded = false;
                                    root.launchApplication(modelData);
                                }
                            }
                        }
                    }
                }
                }
            }

            // Separator
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 1
                color: Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.12)
            }

            // Bottom Bar: Open in Finder
            Rectangle {
                id: openFinderBtn
                Layout.fillWidth: true
                Layout.preferredHeight: 34
                radius: 7
                color: finderMouse.containsMouse ? Kirigami.Theme.highlightColor : "transparent"

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    anchors.rightMargin: 10
                    spacing: 10

                    Kirigami.Icon {
                        Layout.preferredWidth: 22
                        Layout.preferredHeight: 22
                        source: "system-file-manager"
                        smooth: true
                    }

                    PlasmaComponents.Label {
                        Layout.fillWidth: true
                        text: i18n("Open applications folder")
                        color: Kirigami.Theme.textColor
                        font {
                            pixelSize: 14
                            weight: finderMouse.containsMouse ? Font.Medium : Font.Normal
                        }
                    }
                }

                MouseArea {
                    id: finderMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    enabled: root.applicationsFolderUrl.length > 0
                    onClicked: {
                        root.expanded = false;
                        Qt.openUrlExternally(root.applicationsFolderUrl);
                    }
                }
            }
        }
    }
}
