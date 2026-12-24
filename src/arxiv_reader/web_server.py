"""
Web API 模块
paper.axi404.top 的数据接口。网页本身是 web/ 下的 Astro 项目，构建成静态文件由 nginx 直接发，
这里只出 JSON：日期列表、首页概览、某一天的数据、单篇论文、搜索、统计，以及记一次页面访问。
"""

import json
import hashlib
import logging
import re
import threading
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse

from .config import Config, load_config
from .storage import DailyListing, PaperStorage, atomic_write_json
from .topics import match_topics
from .traffic_stats import TrafficStats, get_traffic_stats, shutdown_traffic_stats

logger = logging.getLogger(__name__)

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SUMMARY_VERSION = 5  # 概览统计结构或匹配逻辑变化时重算

# 全局对象（lifespan 里初始化）
storage: Optional[PaperStorage] = None
config: Optional[Config] = None
traffic_stats: Optional[TrafficStats] = None
summaries: Optional["SummaryCache"] = None
paper_count_cache: Optional["MatchingPaperCountCache"] = None


# ---------- 每天的统计（缓存到 data/web_summary_cache.json，重启不用重算） ----------


def _topic_view(data: Dict[str, Any], selected_topic: Optional[str] = None) -> Dict[str, Any]:
    """将磁盘上的原始 arXiv 分类汇总转换成前端的主题视图。"""
    topic_list = config.topics if config else []
    unique: Dict[str, Dict[str, Any]] = {}
    for papers in (data.get("papers_by_category") or {}).values():
        for raw in papers:
            arxiv_id = raw.get("arxiv_id")
            if not arxiv_id:
                continue
            topic_ids = (
                match_topics(
                    str(raw.get("title") or ""),
                    str(raw.get("abstract") or ""),
                    config.topic_keywords,
                    topic_list,
                )
                if config and topic_list
                else []
            )
            if not topic_ids:
                continue
            paper = dict(raw)
            paper["matched_topics"] = topic_ids
            paper["topic_labels"] = [topic.name for topic in topic_list if topic.id in topic_ids]
            previous = unique.get(arxiv_id)
            # 同一论文可能在来源分类中同时是 new 和 cross；展示只保留一份。
            if previous is None or (previous.get("kind") == "cross" and paper.get("kind") == "new"):
                unique[arxiv_id] = paper

    all_papers = list(unique.values())
    topic_summaries = []
    for topic in topic_list:
        matched = [paper for paper in all_papers if topic.id in paper["matched_topics"]]
        topic_summaries.append(
            {
                "id": topic.id,
                "name": topic.name,
                "count": len(matched),
                "translated": sum(
                    bool(paper.get("title_zh")) and bool(paper.get("abstract_zh"))
                    for paper in matched
                ),
            }
        )

    papers = all_papers
    if selected_topic:
        papers = [paper for paper in all_papers if selected_topic in paper["matched_topics"]]
    summary = {
        "total": len(all_papers),
        "translated": sum(
            bool(paper.get("title_zh")) and bool(paper.get("abstract_zh"))
            for paper in all_papers
        ),
        "topics": topic_summaries,
    }
    return {
        "date": data.get("date", ""),
        "format": data.get("format", 3),
        "status": data.get("status") or {},
        "topics": topic_summaries,
        "papers": papers,
        "total_papers": len(papers),
        "summary": summary,
        "selected_topic": selected_topic,
    }


def _topic_signature(current: Optional[Config]) -> str:
    payload = {
        "keywords": current.topic_keywords if current else {},
        "topics": [
            {"id": topic.id, "name": topic.name, "require": topic.require}
            for topic in (current.topics if current else [])
        ],
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()


def summarize(data: Dict[str, Any]) -> Dict[str, Any]:
    """按唯一论文统计主题命中数；arXiv 来源分类仍留在磁盘原始数据中。"""
    return _topic_view(data)["summary"]


class SummaryCache:
    def __init__(self, storage: PaperStorage, current_config: Config):
        self.storage = storage
        self.path = storage.data_dir / "web_summary_cache.json"
        self.topic_signature = _topic_signature(current_config)
        self.lock = threading.Lock()
        self.items: Dict[str, Dict[str, Any]] = {}
        try:
            self.items = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            self.items = {}

    def _stamp(self, day: str) -> Optional[List[float]]:
        try:
            st = self.storage.daily_path(day).stat()
        except OSError:
            return None
        return [st.st_mtime, st.st_size]

    def get(self, day: str, compute: bool = False) -> Optional[Dict[str, Any]]:
        stamp = self._stamp(day)
        if stamp is None:
            return None
        with self.lock:
            item = self.items.get(day)
            if (
                item
                and item.get("stamp") == stamp
                and item.get("v") == SUMMARY_VERSION
                and item.get("topics") == self.topic_signature
            ):
                return item["summary"]
        if not compute:
            return None
        data = self.storage.load_daily_papers(day)
        if not data:
            return None
        summary = summarize(data)
        with self.lock:
            self.items[day] = {
                "stamp": stamp,
                "v": SUMMARY_VERSION,
                "topics": self.topic_signature,
                "summary": summary,
            }
        return summary

    def warm(self) -> None:
        changed = False
        for day in self.storage.list_dates():
            if self.get(day) is None:
                try:
                    self.get(day, compute=True)
                    changed = True
                except Exception as exc:
                    logger.warning(f"统计 {day} 失败: {exc}")
        if changed:
            self.save()

    def save(self) -> None:
        with self.lock:
            snapshot = dict(self.items)
        try:
            atomic_write_json(self.path, snapshot)
        except Exception as exc:
            logger.warning(f"保存统计缓存失败: {exc}")


# ---------- 应用 ----------


@asynccontextmanager
async def lifespan(app: FastAPI):
    global storage, config, traffic_stats, summaries, paper_count_cache
    config_path = getattr(app.state, "config_path", None) or "config/config.yaml"
    config = load_config(config_path, validate=False)
    storage = PaperStorage(config)
    traffic_stats = get_traffic_stats(storage.data_dir / "traffic")
    summaries = SummaryCache(storage, config)
    paper_count_cache = MatchingPaperCountCache(storage, config)
    threading.Thread(target=summaries.warm, name="summary-warm", daemon=True).start()
    logger.info("Web API 已启动")
    yield
    shutdown_traffic_stats()
    logger.info("Web API 已关闭")


app = FastAPI(
    title="ArXiv Reader API",
    description="每日 arXiv 论文数据",
    version="3.0.0",
    lifespan=lifespan,
)
# 某一天的数据有几 MB，压缩以后快很多
app.add_middleware(GZipMiddleware, minimum_size=2048, compresslevel=6)


@app.get("/api/dates")
async def get_dates():
    dates = [
        day
        for day in storage.list_dates()
        if summaries.get(day, compute=True)
        and summaries.get(day).get("total", 0) > 0
    ]
    return {"dates": dates, "total": len(dates)}


@app.get("/api/overview")
async def get_overview():
    """首页：每一天的统计（新的在前；还没算好的是 null，最新一天当场算）、总数和访问量"""
    dates = [
        day
        for day in storage.list_dates()
        if summaries.get(day, compute=True)
        and summaries.get(day).get("total", 0) > 0
    ]
    days = [
        {"date": day, "summary": summaries.get(day, compute=(k == 0))}
        for k, day in enumerate(dates)
    ]
    traffic = traffic_stats.get_summary() if traffic_stats else {}
    return {
        "days": days,
        "stats": {"days": len(dates), "papers": _count_matching_papers()},
        "traffic": {
            "daily": traffic.get("daily", 0),
            "total": traffic.get("total", 0),
        },
    }


@app.post("/api/visit")
async def record_visit():
    """网页打开一次记一次访问（首页、每日页由前端在加载时调用）"""
    if traffic_stats:
        traffic_stats.record_visit()
    return {"ok": True}


@app.get("/api/daily/{date}")
async def get_daily_papers(
    date: str,
    category: Optional[str] = Query(None, description="只要某个分类，比如 cs.RO"),
    kind: Optional[str] = Query(
        None, pattern="^(new|cross)$", description="只要新提交或 cross-list"
    ),
    topic: Optional[str] = Query(None, description="只要一个配置的研究主题"),
):
    """默认返回主题视图；category/kind 参数保留原有 cross-list 查询能力。"""
    if not DATE_RE.match(date) or not storage.daily_path(date).exists():
        raise HTTPException(status_code=404, detail=f"未找到 {date} 的数据")
    data = storage.load_daily_papers(date)
    if not data:
        raise HTTPException(status_code=404, detail=f"未找到 {date} 的数据")
    if not category and not kind:
        valid_topics = {item.id for item in (config.topics if config else [])}
        if topic and topic not in valid_topics:
            raise HTTPException(status_code=404, detail=f"未找到主题 {topic}")
        return JSONResponse(_topic_view(data, selected_topic=topic))

    papers_by_category = data.get("papers_by_category", {})
    if category:
        papers_by_category = {
            k: v for k, v in papers_by_category.items() if k == category
        }
    if kind:
        papers_by_category = {
            k: [p for p in v if p.get("kind", "new") == kind]
            for k, v in papers_by_category.items()
        }
    data["papers_by_category"] = papers_by_category
    data["categories"] = list(papers_by_category.keys())
    data["total_papers"] = len(
        {p["arxiv_id"] for v in papers_by_category.values() for p in v}
    )
    return JSONResponse(data)


@app.get("/api/paper/{arxiv_id}")
async def get_paper(arxiv_id: str):
    paper = storage.load_paper(arxiv_id) if re.match(r"^[\w.\-/]+$", arxiv_id) else None
    if not paper:
        raise HTTPException(status_code=404, detail=f"未找到论文 {arxiv_id}")
    return paper.to_dict()


@app.get("/api/stats")
async def get_stats():
    result = storage.get_statistics()
    result["total_papers"] = _count_matching_papers()
    return result


@app.get("/api/traffic")
async def get_traffic():
    if traffic_stats:
        return traffic_stats.get_stats()
    return {"error": "流量统计未初始化"}


@app.get("/api/search")
async def search_papers(
    q: str = Query(..., min_length=1, description="搜索关键词"),
    days: int = Query(7, ge=1, le=30, description="搜索最近几天的数据"),
):
    """按标题和摘要搜索最近几天的论文"""
    needle = q.lower()
    results: List[Dict[str, Any]] = []
    seen = set()
    for day in storage.list_dates()[:days]:
        data = storage.load_daily_papers(day)
        if not data:
            continue
        for p in _topic_view(data)["papers"]:
            if p.get("arxiv_id") in seen:
                continue
            text = " ".join(
                str(p.get(k) or "")
                for k in ("title", "title_zh", "abstract", "abstract_zh")
            ).lower()
            if needle in text:
                seen.add(p.get("arxiv_id"))
                results.append(p)
    return {"query": q, "results": results, "total": len(results)}


def _count_matching_papers() -> int:
    """返回按当前主题配置匹配的唯一论文数，缓存到 data 目录。"""
    if paper_count_cache is None:
        if not config or not config.topics:
            return storage.count_papers()
        return _compute_matching_paper_count()
    return paper_count_cache.get()


def _compute_matching_paper_count() -> int:
    if not config or not config.topics:
        return storage.count_papers()
    count = 0
    for path in storage.papers_dir.glob("*.json"):
        paper = storage.load_paper(path.stem)
        if paper and match_topics(
            paper.title, paper.abstract, config.topic_keywords, config.topics
        ):
            count += 1
    return count


def refresh_matching_paper_count(current_storage: PaperStorage, current_config: Config) -> int:
    """供抓取进程在论文处理完成后主动刷新首页累计统计。"""
    return MatchingPaperCountCache(current_storage, current_config).get()


class MatchingPaperCountCache:
    """缓存全库主题匹配数；论文文件写入会改变目录时间戳，主题签名变化也会触发重算。"""

    def __init__(self, current_storage: PaperStorage, current_config: Config):
        self.storage = current_storage
        self.config = current_config
        self.path = current_storage.data_dir / "web_paper_count_cache.json"
        self.topic_signature = _topic_signature(current_config)
        self.lock = threading.Lock()
        self.value: Optional[int] = None
        self.directory_stamp: Optional[int] = None
        try:
            cached = json.loads(self.path.read_text(encoding="utf-8"))
            if cached.get("topics") == self.topic_signature:
                self.value = int(cached["count"])
                self.directory_stamp = int(cached["directory_stamp"])
        except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
            pass

    def get(self) -> int:
        with self.lock:
            stamp = self.storage.papers_dir.stat().st_mtime_ns
            if self.value is not None and self.directory_stamp == stamp:
                return self.value
            # 抓取服务是独立进程，会把主动刷新的结果写到同一个 JSON 缓存。
            # API 发现论文目录变化时先读共享缓存，避免在用户请求中重复扫描。
            try:
                cached = json.loads(self.path.read_text(encoding="utf-8"))
                if (
                    cached.get("topics") == self.topic_signature
                    and int(cached["directory_stamp"]) == stamp
                ):
                    self.value = int(cached["count"])
                    self.directory_stamp = stamp
                    return self.value
            except (OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
                pass
            if not self.config.topics:
                count = self.storage.count_papers()
            else:
                count = 0
                for path in self.storage.papers_dir.glob("*.json"):
                    paper = self.storage.load_paper(path.stem)
                    if paper and match_topics(
                        paper.title, paper.abstract,
                        self.config.topic_keywords, self.config.topics,
                    ):
                        count += 1
            # 扫描中可能有论文原子写入，缓存使用完成扫描后的目录时间戳。
            stamp = self.storage.papers_dir.stat().st_mtime_ns
            self.value = count
            self.directory_stamp = stamp
            try:
                atomic_write_json(self.path, {
                    "topics": self.topic_signature,
                    "directory_stamp": stamp,
                    "count": count,
                })
            except OSError as exc:
                logger.warning("保存论文总数缓存失败: %s", exc)
            return count


def run_server(
    host: str = "127.0.0.1",
    port: int = 7298,
    config_path: Optional[str] = None,
    reload: bool = False,
):
    import uvicorn

    print(f"启动 Web API: http://{host}:{port}")
    app.state.config_path = config_path
    uvicorn.run(
        "arxiv_reader.web_server:app" if reload else app,
        host=host,
        port=port,
        reload=reload,
    )


def main():
    import argparse

    parser = argparse.ArgumentParser(description="ArXiv Reader Web API")
    parser.add_argument("--host", default="127.0.0.1", help="监听地址 (默认: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=7298, help="监听端口 (默认: 7298)")
    parser.add_argument("--config", help="配置文件路径")
    parser.add_argument("--reload", action="store_true", help="开发模式 (自动重载)")
    args = parser.parse_args()
    run_server(
        host=args.host, port=args.port, config_path=args.config, reload=args.reload
    )


if __name__ == "__main__":
    main()
