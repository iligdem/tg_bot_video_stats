import json
import uuid
import os

def fix_uuid(uid):
    """Преобразует UUID без дефисов в стандартный формат"""
    uid = uid.replace("-", "")
    try:
        return str(uuid.UUID(uid))
    except:
        raise ValueError(f"Invalid UUID: {uid}")

def load_json(file_path):
    if not os.path.exists(file_path):
        print(f"❌ Файл {file_path} не найден!")
        exit(1)
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)

def generate_sql(data):
    sql_lines = []

    # Создание таблиц (если ещё не в init.sql)
    sql_lines.append("""
-- === Структура таблиц ===
CREATE TABLE IF NOT EXISTS videos (
    id UUID PRIMARY KEY,
    creator_id UUID NOT NULL,
    video_created_at TIMESTAMPTZ NOT NULL,
    views_count INTEGER NOT NULL,
    likes_count INTEGER NOT NULL,
    comments_count INTEGER NOT NULL,
    reports_count INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS video_snapshots (
    id UUID PRIMARY KEY,
    video_id UUID NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    views_count INTEGER NOT NULL,
    likes_count INTEGER NOT NULL,
    comments_count INTEGER NOT NULL,
    reports_count INTEGER NOT NULL,
    delta_views_count INTEGER NOT NULL,
    delta_likes_count INTEGER NOT NULL,
    delta_comments_count INTEGER NOT NULL,
    delta_reports_count INTEGER NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

-- === Индексы ===
CREATE INDEX IF NOT EXISTS idx_videos_creator_id ON videos(creator_id);
CREATE INDEX IF NOT EXISTS idx_videos_video_created_at ON videos(video_created_at);
CREATE INDEX IF NOT EXISTS idx_snapshots_video_id ON video_snapshots(video_id);
CREATE INDEX IF NOT EXISTS idx_snapshots_created_at ON video_snapshots(created_at);

-- === Данные из videos.json ===
""")

    for video in data["videos"]:
        vid = fix_uuid(video["id"])
        cid = fix_uuid(video["creator_id"])
        sql_lines.append(f"""
INSERT INTO videos (
    id, creator_id, video_created_at,
    views_count, likes_count, comments_count, reports_count,
    created_at, updated_at
) VALUES (
    '{vid}', '{cid}', '{video['video_created_at']}',
    {video['views_count']}, {video['likes_count']}, {video['comments_count']}, {video['reports_count']},
    '{video['created_at']}', '{video['updated_at']}'
);
""")

        for snap in video.get("snapshots", []):
            sid = fix_uuid(snap["id"])
            sql_lines.append(f"""
INSERT INTO video_snapshots (
    id, video_id, views_count, likes_count, comments_count, reports_count,
    delta_views_count, delta_likes_count, delta_comments_count, delta_reports_count,
    created_at, updated_at
) VALUES (
    '{sid}', '{vid}',
    {snap['views_count']}, {snap['likes_count']}, {snap['comments_count']}, {snap['reports_count']},
    {snap['delta_views_count']}, {snap['delta_likes_count']}, {snap['delta_comments_count']}, {snap['delta_reports_count']},
    '{snap['created_at']}', '{snap['updated_at']}'
);
""")

    return "\n".join(sql_lines)

# === Запуск ===
if __name__ == "__main__":
    data = load_json("videos.json")
    sql = generate_sql(data)
    with open("init.sql", "w", encoding="utf-8") as f:
        f.write(sql)
    print("✅ init.sql успешно сгенерирован из videos.json")
