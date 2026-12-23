#!/usr/bin/env bash
# 在服务器本地执行。定时任务可重复调用。仅发布前端，后端变更写入日志。
set -Eeuo pipefail

# 先读完整个函数，避免 git merge 更新本脚本时影响正在执行的内容。
main() {

REPO="${REPO:-/root/code/ArxivReader}"
DEST="${DEST:-/var/www/arxivreader}"
BACKUP="${BACKUP:-/var/backups/arxivreader-web/previous}"
STATE="${STATE:-/var/lib/arxivreader-web-deploy}"
BRANCH="${BRANCH:-main}"
export PATH="/root/.nvm/versions/node/v22.23.5/bin:/root/.nvm/versions/node/v22.20.0/bin:$PATH"

log() { printf '%s %s\n' "$(date '+%F %T')" "$*"; }
fail() { log "错误：$*"; exit 1; }
command -v flock >/dev/null || fail "缺少 flock"
mkdir -p "$STATE"
exec 9>"$STATE/deploy.lock"
flock -n 9 || { log "已有部署在运行，退出"; exit 0; }

cd "$REPO"
[[ -z "$(git status --porcelain --untracked-files=no)" ]] || fail "仓库有已跟踪的本地修改，请先检查"
git fetch origin "$BRANCH"
git merge --ff-only "origin/$BRANCH"
[[ "$(git rev-parse HEAD)" == "$(git rev-parse "origin/$BRANCH")" ]] || fail "本地分支与远程不一致"
REV="$(git rev-parse HEAD)"
WEB_TREE="$(git rev-parse "$REV:web")"
LAST_REV="$(cat "$STATE/revision" 2>/dev/null || true)"
if [[ -n "$LAST_REV" && "$LAST_REV" != "$REV" ]] && git cat-file -e "$LAST_REV^{commit}" 2>/dev/null; then
  if [[ -n "$(git diff --name-only "$LAST_REV" "$REV" -- '*.py' requirements.txt setup.py)" ]]; then
    log "检测到后端变更，请检查后手动更新依赖并重启相关服务"
  fi
fi
if [[ "$(cat "$STATE/web-tree" 2>/dev/null || true)" == "$WEB_TREE" ]]; then
  printf '%s\n' "$REV" > "$STATE/revision"
  log "前端无变更，跳过部署"
  exit 0
fi

command -v pnpm >/dev/null || fail "找不到 pnpm，请检查 PATH"
command -v rsync >/dev/null || fail "缺少 rsync"
WORK="$(mktemp -d)"
trap 'rm -rf -- "$WORK"' EXIT
log "构建 $REV"
git archive "$REV" web | tar -x -C "$WORK"
cd "$WORK/web"
pnpm install --frozen-lockfile
pnpm check
pnpm build
[[ -s dist/index.html && -s dist/daily/index.html ]] || fail "构建产物不完整"

# 先完整保存当前站点，备份成功后才替换网站及上一版备份。
[[ -d "$DEST" && -s "$DEST/index.html" ]] || fail "当前站点不存在，停止以保护备份"
mkdir -p "$(dirname "$BACKUP")"
NEW_BACKUP="$(mktemp -d "$(dirname "$BACKUP")/.backup-XXXXXX")"
if ! rsync -a "$DEST/" "$NEW_BACKUP/"; then
  rm -rf -- "$NEW_BACKUP"
  fail "备份失败"
fi
OLD_BACKUP="${BACKUP}.old"
if [[ -e "$OLD_BACKUP" ]]; then rm -rf -- "$NEW_BACKUP"; fail "存在未清理的旧备份，请检查 $OLD_BACKUP"; fi
if [[ -e "$BACKUP" ]]; then mv -- "$BACKUP" "$OLD_BACKUP"; fi
if ! mv -- "$NEW_BACKUP" "$BACKUP"; then
  [[ ! -e "$OLD_BACKUP" ]] || mv -- "$OLD_BACKUP" "$BACKUP"
  fail "无法保存备份"
fi
[[ ! -e "$OLD_BACKUP" ]] || rm -rf -- "$OLD_BACKUP"
log "上一版已备份到 $BACKUP"
if ! rsync -a --delete-after --delay-updates --chmod=D755,F644 dist/ "$DEST/"; then
  log "部署失败，尝试恢复上一版"
  rsync -a --delete-after "$BACKUP/" "$DEST/" || log "恢复失败，请立即检查站点"
  exit 1
fi
printf '%s\n' "$WEB_TREE" > "$STATE/web-tree"
printf '%s\n' "$REV" > "$STATE/revision"
log "前端部署完成 $REV"
}
main "$@"
