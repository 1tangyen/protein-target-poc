import sqlite3 from 'sqlite3';
import { promisify } from 'util';
import * as path from 'path';
import * as fs from 'fs';

export type PipelineStage = "TARGET_INPUT" | "SCORING" | "FOLDING" | "QC" | "COMPLETED";

export interface ScoringMatrix {
  safety: number;
  efficacy: number;
  stability: number;
  logic_gate: number;
}

export interface QCReport {
  clash_count_before: number;
  clash_count_after: number;
  mean_plddt: number;
  status: "PASS" | "FAIL";
}

export interface CARTPipelineState {
  sessionId: string;
  stage: PipelineStage;
  antigenFamily?: string;
  selectedTarget?: string;
  scoringMatrix?: ScoringMatrix;
  pdbText?: string;
  plddt?: number[];
  qcReport?: QCReport;
  lastUpdate: number;
}

const DB_PATH = process.env.DB_PATH || path.join(process.cwd(), 'state', 'orchestrator.db');

// Ensure directory exists
if (!fs.existsSync(path.dirname(DB_PATH))) {
  fs.mkdirSync(path.dirname(DB_PATH), { recursive: true });
}

const db = new sqlite3.Database(DB_PATH);
const run = promisify(db.run.bind(db));
const get = promisify(db.get.bind(db));

// Task 5.1.4: Persistence with SQLite
export async function initDb() {
  await run(`
    CREATE TABLE IF NOT EXISTS sessions (
      sessionId TEXT PRIMARY KEY,
      stage TEXT NOT NULL,
      data TEXT NOT NULL,
      updated_at INTEGER NOT NULL
    )
  `);
  console.log(`Orchestrator DB initialized at ${DB_PATH}`);
}

export async function saveSession(state: CARTPipelineState) {
  const { sessionId, stage, ...rest } = state;
  const now = Date.now();
  await run(
    `INSERT INTO sessions (sessionId, stage, data, updated_at) 
     VALUES (?, ?, ?, ?)
     ON CONFLICT(sessionId) DO UPDATE SET
     stage = excluded.stage,
     data = excluded.data,
     updated_at = excluded.updated_at`,
    [sessionId, stage, JSON.stringify(rest), now]
  );
}

export async function loadSession(sessionId: string): Promise<CARTPipelineState | null> {
  const row: any = await get(`SELECT * FROM sessions WHERE sessionId = ?`, [sessionId]);
  if (!row) return null;
  
  const data = JSON.parse(row.data);
  return {
    sessionId: row.sessionId,
    stage: row.stage as PipelineStage,
    ...data,
    lastUpdate: row.updated_at
  };
}

export class Orchestrator {
  // Task 5.1.1 & 5.1.2: Orchestration Logic
  async next(state: CARTPipelineState): Promise<CARTPipelineState> {
    console.log(`Transitioning from ${state.stage}...`);
    
    switch (state.stage) {
      case "TARGET_INPUT":
        state.stage = "SCORING";
        break;
      case "SCORING":
        state.stage = "FOLDING";
        break;
      case "FOLDING":
        state.stage = "QC";
        break;
      case "QC":
        state.stage = "COMPLETED";
        break;
      case "COMPLETED":
        console.log("Pipeline already completed.");
        break;
      default:
        throw new Error(`Unknown stage: ${state.stage}`);
    }
    
    state.lastUpdate = Date.now();
    await saveSession(state);
    return state;
  }
}
