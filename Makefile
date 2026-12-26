PREFIX ?= /usr/local
DESTDIR ?=
PYTHON ?= python3
APP_ID = gr.brownbear.Zatrikion
VERSION = $(shell sed -n 's/^VERSION = "\(.*\)"/\1/p' zatrikion/__init__.py)
APPDIR = $(PREFIX)/share/zatrikion

MO = $(patsubst po/%.po,zatrikion/locale/%/LC_MESSAGES/zatrikion.mo,$(wildcard po/*.po))

.PHONY: check install dist mo pot

mo: $(MO)

zatrikion/locale/%/LC_MESSAGES/zatrikion.mo: po/%.po
	mkdir -p $(dir $@)
	msgfmt --check -o $@ $<

# Refresh the template and the translations after changing any text
pot:
	xgettext -L Python -k_ -kngettext:1,2 --from-code=UTF-8 --add-comments=Translators \
		--package-name=zatrikion --msgid-bugs-address=https://github.com/giannistolou/zatrikion/issues \
		-o po/zatrikion.pot $$(find zatrikion -name '*.py' | sort)
	for f in po/*.po; do msgmerge --update --backup=none $$f po/zatrikion.pot; done

check: mo
	$(PYTHON) -m unittest discover -s tests
	desktop-file-validate data/$(APP_ID).desktop
	appstreamcli validate --no-net data/$(APP_ID).metainfo.xml

install: mo
	for f in $$(find zatrikion -name '*.py' -o -name '*.mo') $$(find data/fonts data/lucide data/icons -type f) $$(find data/sounds -name '*.wav'); do \
		install -Dm644 $$f $(DESTDIR)$(APPDIR)/$$f || exit 1; done
	install -d $(DESTDIR)$(PREFIX)/bin
	printf '#!/bin/sh\nPYTHONPATH="%s$${PYTHONPATH:+:$$PYTHONPATH}" exec python3 -m zatrikion "$$@"\n' '$(APPDIR)' > $(DESTDIR)$(PREFIX)/bin/zatrikion
	chmod 755 $(DESTDIR)$(PREFIX)/bin/zatrikion
	install -Dm644 data/$(APP_ID).desktop $(DESTDIR)$(PREFIX)/share/applications/$(APP_ID).desktop
	install -Dm644 data/$(APP_ID).metainfo.xml $(DESTDIR)$(PREFIX)/share/metainfo/$(APP_ID).metainfo.xml
	install -Dm644 data/icons/hicolor/scalable/apps/$(APP_ID).svg $(DESTDIR)$(PREFIX)/share/icons/hicolor/scalable/apps/$(APP_ID).svg

dist:
	mkdir -p dist
	tar -czf dist/zatrikion-$(VERSION).tar.gz --transform 's,^,zatrikion-$(VERSION)/,' \
		--exclude=__pycache__ --exclude=locale zatrikion data po tests Makefile LICENSE README.md
