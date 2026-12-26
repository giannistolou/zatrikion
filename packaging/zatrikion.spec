Name:           zatrikion
Version:        0.1.0
Release:        1%{?dist}
Summary:        Play on Lichess and review your games with Stockfish
# python-chess (bundled) is GPL-3.0-or-later, Lucide icons ISC and MIT, fonts OFL-1.1
License:        GPL-3.0-or-later AND ISC AND MIT AND OFL-1.1
URL:            https://github.com/giannistolou/zatrikion
Source0:        %{name}-%{version}.tar.gz
# Fedora does not package python-chess
Source1:        https://files.pythonhosted.org/packages/bf/9f/21f94e62f427b3861cff277841239756a067fe6e6877abf7b3a17b9a1146/chess-2.0.0-py3-none-any.whl
BuildArch:      noarch

BuildRequires:  make
BuildRequires:  gettext
BuildRequires:  python3-devel
BuildRequires:  desktop-file-utils
BuildRequires:  appstream
Requires:       python3 >= 3.11
Requires:       python3-gobject
Requires:       python3-cairo
Requires:       gtk4
Requires:       libadwaita >= 1.8
Requires:       librsvg2
# Move sounds
Requires:       gstreamer1-plugins-good
Requires:       libsecret
Requires:       stockfish
Provides:       bundled(python3dist(chess)) = 2.0.0

%description
A GNOME chess app: play on Lichess, solve puzzles, and review your games with
Stockfish on your own computer. Not affiliated with Lichess or Chess.com.

%prep
%autosetup

%build

%install
%make_install PREFIX=%{_prefix}
python3 -m zipfile -e %{SOURCE1} %{buildroot}%{_datadir}/zatrikion

%check
PYTHONPATH=%{buildroot}%{_datadir}/zatrikion PYTHONDONTWRITEBYTECODE=1 make check

%files
%license LICENSE
%doc README.md
%{_bindir}/zatrikion
%{_datadir}/zatrikion/
%{_datadir}/applications/gr.brownbear.Zatrikion.desktop
%{_datadir}/metainfo/gr.brownbear.Zatrikion.metainfo.xml
%{_datadir}/icons/hicolor/scalable/apps/gr.brownbear.Zatrikion.svg
