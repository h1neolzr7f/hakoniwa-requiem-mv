# Hakoniwa Requiem MV Architecture

`hakoniwa-requiem-mv` is a data-driven **Remotion (React 19 + TypeScript)** music video production pipeline that couples offline Python audio/vision preprocessing with declarative procedural cinematography.

## End-to-End Production Pipeline

```mermaid
flowchart LR
    subgraph Media["Raw Media & Prompts"]
        MP3["audio/箱庭的镇魂曲.mp3"]
        LRC["audio/lyrics.txt"]
        IMG["assets/{scenes,keyframes,props}"]
        VID["videos/video-*.mp4"]
        PRM["PROMPTS.md"]
    end

    subgraph Pre["Offline Python / FFmpeg Preprocessing (tools/)"]
        AA["analyze_audio.py\n(RMS / onset / low / beats)"]
        AL["align.py + Whisper\n(Char-level forced alignment)"]
        DP["depth.py + upscale.py\n(2.5D depth maps & textures)"]
        PA["prepare_assets.sh\n(1080p Lanczos video prep)"]
        VR["verify_project.py\n(Timeline ↔ Asset ↔ Lyric integrity)"]
    end

    subgraph Data["Structured Timeline Data (mv/src/data/)"]
        AJ["audio.json"]
        LJ["lyrics.json (42 lines)"]
        PJ["prologue.json / omake.json"]
    end

    subgraph Remotion["Remotion Composition Engine (mv/src/)"]
        TL["timeline.tsx\n(Beat/char-synced Shot graph)"]
        FX["DepthImage / VideoShot / Particles / Fx / Lyrics / Post"]
        OUT["out/hakoniwa-requiem.mp4 (1080p)"]
    end

    MP3 --> AA --> AJ
    MP3 --> AL
    LRC --> AL --> LJ
    IMG --> DP --> PA
    VID --> PA
    AJ --> TL
    LJ --> TL
    PJ --> TL
    PA --> FX
    TL --> FX --> OUT
    TL -.-> VR
    IMG -.-> VR
    VID -.-> VR
    LJ -.-> VR
    AJ -.-> VR
```

## Key Engineering Invariants

1. **Character-Synchronized Cinematography**: `timeline.tsx` binds cuts (`cutAt(i)`) and FX cues (`charT(i, '停')`) directly to character timestamps in `lyrics.json`, eliminating drift when audio timing is refined.
2. **Offline Consistency Gate**: `make verify` (`tools/verify_project.py`) guarantees zero dangling image/video references, zero duplicate shot IDs, monotonic beat & character timestamps, and valid `charT()` character lookups prior to expensive 1080p Remotion renders.
3. **Deterministic Reproducibility**: `PROMPTS.md` preserves asset generation lineage alongside `mv/src/data/*.json` so any shot or subtitle pass can be iterated independently.
