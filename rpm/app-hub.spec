# Built by build-rpm.sh from files staged by stage-files.sh (not from a source tarball).
%global debug_package %{nil}
%global __os_install_post %{nil}
%undefine __brp_mangle_shebangs

Name:           app-hub
Version:        %{app_version}
Release:        1
Summary:        Install, update and remove apps from GitHub, deb, snap, Flatpak and AppImage
License:        GPL-3.0-or-later
URL:            https://github.com/Hafij-DEU/Application-hub
BuildArch:      noarch
Requires:       python3, python3-gobject, gtk4 >= 4.14, libadwaita >= 1.5, polkit
Recommends:     flatpak, squashfs-tools

%description
Reefora Hub (formerly App Hub) installs, updates and uninstalls the author's apps from their GitHub
releases, lists every installed app (deb, snap, Flatpak, AppImage), installs
AppImage and Flatpak files, and finds install methods with AI. Features that
manage .deb packages need apt and dpkg, which RPM systems do not have.

%install
cp -a %{stage}/. %{buildroot}/

%files
/usr/bin/app-hub
/usr/lib/app-hub
/usr/share/applications/io.github.hafij_bge.AppHub.desktop
/usr/share/icons/hicolor/*/apps/io.github.hafij_bge.AppHub.*
/usr/share/polkit-1/actions/io.github.hafij_bge.AppHub.policy
/usr/share/dbus-1/services/io.github.hafij_bge.AppHub.service
%config(noreplace) /etc/xdg/autostart/app-hub-login-check.desktop
%doc /usr/share/doc/app-hub
