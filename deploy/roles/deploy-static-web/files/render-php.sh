#!/bin/bash
# Renders a PHP website to static files, so no PHP runs when the website is served.
# Runs in a throwaway PHP container without network access, with the website mounted read-only at /src and the output folder at /out.
#   - Every file is copied to /out
#   - Every PHP page is run once, and its output replaces the page in /out (keeping the .php name, so the URLs do not change)
#   - PHP files in folders starting with `_` (such as `_Templates`) are only included by the pages, so they are not published
# Any PHP error or warning fails the rendering, so a broken page is never published.
set -euo pipefail

find /out -mindepth 1 -delete
cp -R /src/. /out/
find /out -path '*/_*' -name '*.php' -delete

cd /src
find . -name '*.php' ! -path '*/_*' > /tmp/pages
while IFS= read -r page; do
    # Run from the folder of the page, as PHP-FPM does, so its relative includes resolve the same way
    if ! (cd "$(dirname "$page")" && php -d display_errors=stderr "$(basename "$page")") > "/out/$page" 2> /tmp/errors \
        || [ -s /tmp/errors ]; then
        echo "Rendering ${page#./} failed:" >&2
        cat /tmp/errors >&2
        exit 1
    fi
    echo "Rendered ${page#./}"
done < /tmp/pages
