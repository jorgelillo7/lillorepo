# interactive_fiction — Claude Notes

Skills specific to this package: they assume a Twine/Harlowe story played by this
reader, each scene in its 3D room. Read `/CLAUDE.md` and
`/.claude/CLAUDE.md` first; the repo-wide rules apply here too.

The stories themselves are **never in git** (the repo is public, the text is
the author's). They live in `stories/<series>/`, gitignored, and every skill
here reads and writes there.

## Skills

| Skill | When |
|---|---|
| [`chapter`](skills/chapter/SKILL.md) | A chapter starts, arrives or changes, or the question is where it stands: the fixed road from the author's draft to the live site, watched by `npm run chapter`. Start here; it calls the other two. |
| [`scene-art`](skills/scene-art/SKILL.md) | A chapter arrives or changes, or a scene needs new art: keep the art bible, compose the prompts, take the generated images in, place the hotspots, check, publish. |
| [`scene-3d`](skills/scene-3d/SKILL.md) | A chapter's scenes need their 3D rooms, or a room looks wrong: a World Labs world per room or a mesh room from our own generator, the camera fitted so the hotspots land, a new view painted when a picture is wrong for 3D, played through, handed to the author. |
