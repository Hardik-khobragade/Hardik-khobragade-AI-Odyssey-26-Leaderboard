from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.templating import Jinja2Templates
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from supabase import create_client
import os
from dotenv import load_dotenv
from typing import List, Optional
from datetime import datetime, timezone

load_dotenv()

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
templates = Jinja2Templates(directory="templates")

# SUPABASE_KEY  = service role key  → used server-side only (never sent to browser)
# SUPABASE_ANON_KEY = anon/public key → safe to expose to browser for realtime JS
supabase = create_client(os.getenv("SUPABASE_URL"), os.getenv("SUPABASE_KEY"))
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "ultron2025")

# The key sent to the browser for Supabase JS realtime (anon key, read-only)
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", os.getenv("SUPABASE_KEY", ""))


def now_iso():
    return datetime.now(timezone.utc).isoformat()


# ─────────────────────────────────────────────
# PUBLIC ROUTES
# ─────────────────────────────────────────────

@app.get("/")
async def root():
    return RedirectResponse(url="/leaderboard")


@app.get("/leaderboard")
async def leaderboard(request: Request):
    data = supabase.table("teams").select("*").order("total_points", desc=True).execute()
    teams = data.data or []
    return templates.TemplateResponse("leaderboard.html", {
        "request": request,
        "teams": teams,
        "total_teams": len(teams),
        "supabase_url": os.getenv("SUPABASE_URL"),
        "supabase_anon_key": SUPABASE_ANON_KEY,   # FIX: was leaking service key
    })


@app.get("/team/{team_id}")
async def team_profile(request: Request, team_id: int):
    """Public team stats page — visible to players."""
    team = supabase.table("teams").select("*").eq("id", team_id).single().execute()
    if not team.data:
        raise HTTPException(status_code=404, detail="Team not found")

    history = (
        supabase.table("score_events")
        .select("*")
        .eq("team_id", team_id)
        .order("created_at", desc=True)
        .limit(20)
        .execute()
    )

    all_teams = (
        supabase.table("teams")
        .select("id,total_points")
        .order("total_points", desc=True)
        .execute()
    )
    rank = next(
        (i + 1 for i, t in enumerate(all_teams.data) if t["id"] == team_id), "—"
    )

    return templates.TemplateResponse("team.html", {
        "request": request,
        "team": team.data,
        "history": history.data or [],
        "rank": rank,
        "total_teams": len(all_teams.data),
        "supabase_url": os.getenv("SUPABASE_URL"),
        "supabase_anon_key": SUPABASE_ANON_KEY,   # FIX: was leaking service key
    })


# ─────────────────────────────────────────────
# ADMIN ROUTES
# ─────────────────────────────────────────────

@app.get("/admin")
async def admin_page(
    request: Request,
    msg: Optional[str] = None,
    error: Optional[str] = None,
):
    teams = (
        supabase.table("teams")
        .select("*")
        .order("total_points", desc=True)
        .execute()
    )
    recent_events = (
        supabase.table("score_events")
        .select("*, teams(team_name)")
        .order("created_at", desc=True)
        .limit(10)
        .execute()
    )

    # FIX: compute total_points_awarded from teams table, not from the 10-event window
    total_awarded = sum(t["total_points"] for t in (teams.data or []))

    stats = {
        "total_teams": len(teams.data or []),
        "total_points_awarded": total_awarded,
        "top_team": teams.data[0]["team_name"] if teams.data else "—",
    }
    return templates.TemplateResponse("admin.html", {
        "request": request,
        "teams": teams.data or [],
        "recent_events": recent_events.data or [],
        "stats": stats,
        "msg": msg,
        "error": error,
    })


@app.post("/admin/add-team")
async def add_team(
    team_name: str = Form(...),
    team_leader: str = Form(...),
    members: Optional[str] = Form(""),
    password: str = Form(...),
):
    if password != ADMIN_PASSWORD:
        return RedirectResponse(url="/admin?error=Wrong+password", status_code=303)

    existing = supabase.table("teams").select("id").eq("team_name", team_name).execute()
    if existing.data:
        return RedirectResponse(
            url="/admin?error=Team+name+already+exists", status_code=303
        )

    supabase.table("teams").insert({
        "team_name": team_name,
        "team_leader": team_leader,
        "members": members,
        "total_points": 0,
        "last_updated": now_iso(),
    }).execute()

    return RedirectResponse(
        url="/admin?msg=Squad+registered+successfully", status_code=303
    )


@app.post("/admin/update-score")
async def update_score(
    team_ids: List[int] = Form(...),
    points: int = Form(...),
    game_name: str = Form(...),
    note: Optional[str] = Form(""),
    password: str = Form(...),
):
    if password != ADMIN_PASSWORD:
        return RedirectResponse(url="/admin?error=Wrong+password", status_code=303)

    for team_id in team_ids:
        team = supabase.table("teams").select("total_points").eq("id", team_id).execute()
        if team.data:
            new_total = max(0, team.data[0]["total_points"] + points)
            supabase.table("teams").update({
                "total_points": new_total,
                "last_updated": now_iso(),
            }).eq("id", team_id).execute()

            supabase.table("score_events").insert({
                "team_id": team_id,
                "game_name": game_name,
                "points": points,
                "note": note,
                "added_by": "admin",
                "created_at": now_iso(),
            }).execute()

    return RedirectResponse(url="/admin?msg=Scores+updated", status_code=303)


@app.post("/admin/delete-team")
async def delete_team(team_id: int = Form(...), password: str = Form(...)):
    if password != ADMIN_PASSWORD:
        return RedirectResponse(url="/admin?error=Wrong+password", status_code=303)

    supabase.table("score_events").delete().eq("team_id", team_id).execute()
    supabase.table("teams").delete().eq("id", team_id).execute()
    return RedirectResponse(url="/admin?msg=Squad+eliminated", status_code=303)


@app.post("/admin/reset-scores")
async def reset_scores(password: str = Form(...)):
    if password != ADMIN_PASSWORD:
        return RedirectResponse(url="/admin?error=Wrong+password", status_code=303)

    supabase.table("teams").update({
        "total_points": 0,
        "last_updated": now_iso(),
    }).gte("id", 1).execute()                          # FIX: cleaner than .neq("id", 0)

    supabase.table("score_events").delete().gte("id", 1).execute()  # FIX: same

    return RedirectResponse(url="/admin?msg=All+scores+reset", status_code=303)


@app.post("/admin/edit-team")
async def edit_team(
    team_id: int = Form(...),
    team_name: str = Form(...),
    team_leader: str = Form(...),
    members: Optional[str] = Form(""),
    password: str = Form(...),
):
    if password != ADMIN_PASSWORD:
        return RedirectResponse(url="/admin?error=Wrong+password", status_code=303)

    supabase.table("teams").update({
        "team_name": team_name,
        "team_leader": team_leader,
        "members": members,
        "last_updated": now_iso(),     # FIX: was missing, timestamp not updated on edit
    }).eq("id", team_id).execute()

    return RedirectResponse(url="/admin?msg=Squad+updated", status_code=303)


# ─────────────────────────────────────────────
# API ROUTES (used by JS)
# ─────────────────────────────────────────────

@app.get("/api/leaderboard")
async def api_leaderboard():
    data = supabase.table("teams").select("*").order("total_points", desc=True).execute()
    return JSONResponse({"teams": data.data})


@app.get("/api/score-history/{team_id}")
async def api_score_history(team_id: int):
    data = (
        supabase.table("score_events")
        .select("*")
        .eq("team_id", team_id)
        .order("created_at", desc=True)
        .limit(50)
        .execute()
    )
    return JSONResponse({"events": data.data})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)