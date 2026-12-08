#!/bin/bash
# Live FM verification against the panel UI (as testdrive) + helper negatives.
# Runs inside plazapanel-test. Prints PASS/FAIL per operation.
BASE=http://127.0.0.1:8000
PK=3
SHARED=/srv/plazapanel-apps/site-3/shared
PW=$(sed -n 's/^testdrive password: //p' /root/testdrive-panel.txt)
JAR=$(mktemp)
PASS=0; FAIL=0
ok()   { echo "PASS: $1"; PASS=$((PASS+1)); }
bad()  { echo "FAIL: $1"; FAIL=$((FAIL+1)); }
check(){ if eval "$2"; then ok "$1"; else bad "$1"; fi; }

# --- login ---
HTML=$(curl -s -c "$JAR" --max-time 30 "$BASE/accounts/login/")
TOKEN=$(printf '%s' "$HTML" | grep -o 'name="csrfmiddlewaretoken" value="[^"]*"' | head -1 | sed 's/.*value="//;s/"//')
curl -s -o /dev/null -b "$JAR" -c "$JAR" --max-time 30 -e "$BASE/accounts/login/" \
  --data-urlencode "csrfmiddlewaretoken=$TOKEN" --data-urlencode "username=testdrive" \
  --data-urlencode "password=$PW" "$BASE/accounts/login/?next=/dashboard/"

get_token() { # $1 = url
  curl -s -b "$JAR" --max-time 30 "$1" | grep -o 'name="csrfmiddlewaretoken" value="[^"]*"' | head -1 | sed 's/.*value="//;s/"//'
}
post() { # $1 = url, rest = curl args
  local url=$1; shift
  curl -s -o /tmp/fm-post.out -w '%{http_code}' -b "$JAR" --max-time 60 -e "$url" "$@" "$url"
}

# clean slate
rm -rf "$SHARED/fmtest"
mkdir -p /tmp/fmstage

# 1. browse shared root
CODE=$(curl -s -o /tmp/fm-browse.html -w '%{http_code}' -b "$JAR" --max-time 30 "$BASE/websites/$PK/files/?root=shared&path=")
check "browse shared root (HTTP $CODE)" "[ '$CODE' = 200 ] && grep -q 'File Manager' /tmp/fm-browse.html"

# 2. upload a file into fmtest (mkdir first via UI)
T=$(get_token "$BASE/websites/$PK/files/?root=shared&path=")
post "$BASE/websites/$PK/files/mkdir/" -F "csrfmiddlewaretoken=$T" -F "root=shared" -F "path=" -F "name=fmtest" >/dev/null
check "mkdir fmtest" "[ -d $SHARED/fmtest ] && [ \"\$(stat -c %U $SHARED/fmtest)\" = ppapp3 ]"

echo "hello fm world" > /tmp/fmstage/hello.txt
T=$(get_token "$BASE/websites/$PK/files/?root=shared&path=fmtest")
post "$BASE/websites/$PK/files/upload/" -F "csrfmiddlewaretoken=$T" -F "root=shared" -F "path=fmtest" \
  -F "uploaded_file=@/tmp/fmstage/hello.txt" -F "destination_path=" >/dev/null
check "upload file" "[ -f $SHARED/fmtest/hello.txt ] && [ \"\$(stat -c %U $SHARED/fmtest/hello.txt)\" = ppapp3 ] && grep -q 'hello fm world' $SHARED/fmtest/hello.txt"

# 3. upload a folder tree
mkdir -p /tmp/fmstage/tree/sub/deep
echo "A" > /tmp/fmstage/tree/a.txt
echo "B" > /tmp/fmstage/tree/sub/b.txt
echo "C" > /tmp/fmstage/tree/sub/deep/c.txt
T=$(get_token "$BASE/websites/$PK/files/?root=shared&path=fmtest")
post "$BASE/websites/$PK/files/upload-folder/" -F "csrfmiddlewaretoken=$T" -F "root=shared" -F "path=fmtest" \
  -F "folder_files=@/tmp/fmstage/tree/a.txt" -F "folder_paths=tree/a.txt" \
  -F "folder_files=@/tmp/fmstage/tree/sub/b.txt" -F "folder_paths=tree/sub/b.txt" \
  -F "folder_files=@/tmp/fmstage/tree/sub/deep/c.txt" -F "folder_paths=tree/sub/deep/c.txt" >/dev/null
check "upload folder tree" "[ -f $SHARED/fmtest/tree/sub/deep/c.txt ] && [ \"\$(stat -c %U $SHARED/fmtest/tree/sub/b.txt)\" = ppapp3 ]"

# 4. create a file with content
T=$(get_token "$BASE/websites/$PK/files/?root=shared&path=fmtest")
post "$BASE/websites/$PK/files/create/?root=shared&path=fmtest" \
  --data-urlencode "csrfmiddlewaretoken=$T" --data-urlencode "path=fmtest/created.txt" \
  --data-urlencode "content=first version" >/dev/null
check "create file with content" "grep -q 'first version' $SHARED/fmtest/created.txt"

# 5. edit it
T=$(get_token "$BASE/websites/$PK/files/edit/?root=shared&file=fmtest/created.txt")
post "$BASE/websites/$PK/files/edit/?root=shared&file=fmtest/created.txt" \
  --data-urlencode "csrfmiddlewaretoken=$T" --data-urlencode "path=fmtest/created.txt" \
  --data-urlencode "content=second version" >/dev/null
check "edit file" "grep -q 'second version' $SHARED/fmtest/created.txt"

# 6. rename
T=$(get_token "$BASE/websites/$PK/files/?root=shared&path=fmtest")
post "$BASE/websites/$PK/files/rename/" -F "csrfmiddlewaretoken=$T" -F "root=shared" -F "path=fmtest/created.txt" -F "new_name=renamed.txt" >/dev/null
check "rename" "[ -f $SHARED/fmtest/renamed.txt ] && [ ! -e $SHARED/fmtest/created.txt ]"

# 7. copy into tree/sub
post "$BASE/websites/$PK/files/copy/" -F "csrfmiddlewaretoken=$T" -F "root=shared" -F "path=fmtest/renamed.txt" -F "dest_dir=fmtest/tree/sub" >/dev/null
check "copy" "[ -f $SHARED/fmtest/tree/sub/renamed.txt ] && [ -f $SHARED/fmtest/renamed.txt ]"

# 8. move the original into tree
post "$BASE/websites/$PK/files/move/" -F "csrfmiddlewaretoken=$T" -F "root=shared" -F "path=fmtest/renamed.txt" -F "dest_dir=fmtest/tree" >/dev/null
check "move" "[ -f $SHARED/fmtest/tree/renamed.txt ] && [ ! -e $SHARED/fmtest/renamed.txt ]"

# 9. zip the tree folder
post "$BASE/websites/$PK/files/zip/" -F "csrfmiddlewaretoken=$T" -F "root=shared" -F "path=fmtest" \
  -F "selected=fmtest/tree" -F "archive_name=treebak.zip" >/dev/null
check "zip folder" "[ -f $SHARED/fmtest/treebak.zip ] && python3 -c \"import zipfile; n=zipfile.ZipFile('$SHARED/fmtest/treebak.zip').namelist(); assert 'fmtest/tree/sub/deep/c.txt' in n, n\""

# 10. download the zip and verify bytes
curl -s -b "$JAR" --max-time 60 -o /tmp/fmstage/dl.zip "$BASE/websites/$PK/files/download/?root=shared&file=fmtest/treebak.zip"
check "download file" "cmp -s /tmp/fmstage/dl.zip $SHARED/fmtest/treebak.zip"

# 11. download the tree folder as zip
curl -s -b "$JAR" --max-time 60 -o /tmp/fmstage/dltree.zip "$BASE/websites/$PK/files/download/?root=shared&file=fmtest/tree&zip=1"
check "download folder as zip" "python3 -c \"import zipfile; n=zipfile.ZipFile('/tmp/fmstage/dltree.zip').namelist(); assert any(x.endswith('tree/a.txt') for x in n), n\""

# 12. extract the zip into a fresh dir
post "$BASE/websites/$PK/files/mkdir/" -F "csrfmiddlewaretoken=$T" -F "root=shared" -F "path=fmtest" -F "name=restored" >/dev/null
post "$BASE/websites/$PK/files/extract/" -F "csrfmiddlewaretoken=$T" -F "root=shared" -F "path=fmtest/treebak.zip" -F "dest_dir=fmtest/restored" >/dev/null
check "extract zip" "[ -f $SHARED/fmtest/restored/fmtest/tree/sub/b.txt ]"

# 13. tar extract: build a tar on disk as ppapp3-owned, then extract via UI
runuser -u ppapp3 -- tar -czf "$SHARED/fmtest/pack.tar.gz" -C "$SHARED/fmtest" tree/a.txt
post "$BASE/websites/$PK/files/extract/" -F "csrfmiddlewaretoken=$T" -F "root=shared" -F "path=fmtest/pack.tar.gz" -F "dest_dir=fmtest/restored" >/dev/null
check "extract tar.gz" "[ -f $SHARED/fmtest/restored/tree/a.txt ]"

# 14. recursive delete
T=$(get_token "$BASE/websites/$PK/files/delete/?root=shared&file=fmtest/restored")
post "$BASE/websites/$PK/files/delete/?root=shared&file=fmtest/restored" \
  --data-urlencode "csrfmiddlewaretoken=$T" --data-urlencode "path=fmtest/restored" --data-urlencode "root=shared" >/dev/null
check "recursive delete" "[ ! -e $SHARED/fmtest/restored ]"

# 15. traversal attempt through the UI list
curl -s -b "$JAR" --max-time 30 "$BASE/websites/$PK/files/?root=shared&path=../" -o /tmp/fm-trav.html
check "traversal refused" "grep -q 'escapes the site root' /tmp/fm-trav.html && ! grep -q 'environment.json' /tmp/fm-trav.html"

# 16. symlink escape: plant a link to /etc inside fmtest, try to read it via edit
ln -sf /etc/hostname "$SHARED/fmtest/escape.txt"
chown -h ppapp3:ppapp3 "$SHARED/fmtest/escape.txt" 2>/dev/null || true
curl -s -b "$JAR" --max-time 30 "$BASE/websites/$PK/files/edit/?root=shared&file=fmtest/escape.txt" -o /tmp/fm-sym.html
check "symlink escape refused" "! grep -q 'plazapanel-test' /tmp/fm-sym.html"

# 17. protected file: environment.json cannot be deleted
T=$(get_token "$BASE/websites/$PK/files/delete/?root=shared&file=environment.json")
post "$BASE/websites/$PK/files/delete/?root=shared&file=environment.json" \
  --data-urlencode "csrfmiddlewaretoken=$T" --data-urlencode "path=environment.json" --data-urlencode "root=shared" >/dev/null
check "protected environment.json survives delete" "[ -f $SHARED/environment.json ]"

# 18. helper negatives (direct, as root): wrong user for a django root
OUT=$(echo '{"root":"/srv/plazapanel-apps/site-3/shared","user":"ppapp2","op":"list","path":""}' | /usr/local/bin/plazapanel-fileops 2>&1)
check "helper rejects mismatched site user" "printf '%s' \"\$OUT\" | grep -q 'does not match'"
OUT=$(echo '{"root":"/srv/plazapanel-apps/site-3/shared","user":"root","op":"list","path":""}' | /usr/local/bin/plazapanel-fileops 2>&1)
check "helper refuses root user" "printf '%s' \"\$OUT\" | grep -q 'privileged'"

echo "=== FM RESULT: $PASS passed, $FAIL failed ==="
rm -f "$JAR"
