import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  ListToolsRequestSchema,
  CallToolRequestSchema,
  ErrorCode,
  McpError,
} from "@modelcontextprotocol/sdk/types.js";
import * as fs from 'fs';
import * as path from 'path';
import * as http from 'http';
import { initDb, Orchestrator, loadSession, saveSession } from '../agent/orchestrator.js';

const PORT = 3001;
const DATA_PATH = path.join(process.cwd(), 'data/fixtures/sample_scores.json');
const orchestrator = new Orchestrator();

// Init database on start
initDb().catch(console.error);

// --- Helper Functions ---
const getScores = () => {
  try {
    const rawData = fs.readFileSync(DATA_PATH, 'utf8');
    return JSON.parse(rawData);
  } catch (error) {
    console.error("Error reading scores:", error);
    return { antigen_family: "Unknown", candidates: [], matrix: {} };
  }
};

/**
 * Shared logic for tool execution.
 */
const executeTool = (name: string, args: any) => {
  const data = getScores();
  switch (name) {
    case "score_cart_target": {
      const { gene } = args as { gene: string };
      const matrix = data.matrix || {};
      const geneData = matrix[gene];
      if (!geneData) {
        throw new McpError(ErrorCode.InvalidParams, `Target gene '${gene}' not found in matrix.`);
      }
      return { ...geneData, rank: 1 };
    }
    case "get_precomputed_matrix": {
      return {
        candidates: data.candidates,
        matrix: data.matrix,
      };
    }
    case "search_protein_docs":
      return { text: "Stub: search_protein_docs results for query." };
    case "summarize_protein_findings":
      return { text: "Stub: summarize_protein_findings for gene." };
    default:
      throw new McpError(ErrorCode.MethodNotFound, `Unknown tool: ${name}`);
  }
};

// --- MCP Server Implementation ---
const server = new Server(
  {
    name: "TargetLens-Core",
    version: "2.0.0",
  },
  {
    capabilities: {
      tools: {},
    },
  }
);

server.setRequestHandler(ListToolsRequestSchema, async () => {
  return {
    tools: [
      {
        name: "search_protein_docs",
        description: "Targeted extraction of dynamic protein states from technical corpora.",
        inputSchema: {
          type: "object",
          properties: {
            query: { type: "string", description: "Search query" },
          },
          required: ["query"],
        },
      },
      {
        name: "summarize_protein_findings",
        description: "Strategic compression of structural biology insights.",
        inputSchema: {
          type: "object",
          properties: {
            gene: { type: "string", description: "Gene name" },
          },
          required: ["gene"],
        },
      },
      {
        name: "score_cart_target",
        description: "Calculate safety, efficacy, stability, and logic gate scores for a CAR-T target.",
        inputSchema: {
          type: "object",
          properties: {
            gene: { type: "string", description: "Gene name (e.g., CD19)" },
            tumor_type: { type: "string", description: "Target tumor type (e.g., B-ALL)" },
          },
          required: ["gene", "tumor_type"],
        },
      },
      {
        name: "get_precomputed_matrix",
        description: "Retrieve the full precomputed scoring matrix for a target family.",
        inputSchema: {
          type: "object",
          properties: {
            antigen_family: { type: "string", description: "Antigen family (e.g., CD antigens)" },
          },
          required: ["antigen_family"],
        },
      },
    ],
  };
});

server.setRequestHandler(CallToolRequestSchema, async (request) => {
  try {
    const result = executeTool(request.params.name, request.params.arguments);
    return {
      content: [
        {
          type: "text",
          text: JSON.stringify(result, null, 2),
        },
      ],
    };
  } catch (err: any) {
    if (err instanceof McpError) throw err;
    throw new McpError(ErrorCode.InternalError, err.message);
  }
});

// --- HTTP Server for Health Check and SSE ---
const httpServer = http.createServer((req, res) => {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');

  if (req.method === 'OPTIONS') {
    res.writeHead(200);
    res.end();
    return;
  }

  if (req.method === 'GET' && req.url === '/health') {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ status: 'ok' }));
    return;
  }

  // --- Pipeline Orchestration Endpoints (Epic 5) ---
  if (req.method === 'POST' && req.url === '/pipeline/start') {
    let body = '';
    req.on('data', chunk => body += chunk.toString());
    req.on('end', async () => {
      try {
        const input = JSON.parse(body);
        const sessionId = input.sessionId || `session_${Date.now()}`;
        const initialState = {
          sessionId,
          stage: "TARGET_INPUT",
          antigenFamily: input.antigenFamily,
          lastUpdate: Date.now()
        };
        await saveSession(initialState as any);
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify(initialState));
      } catch (err: any) {
        res.writeHead(500, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: err.message }));
      }
    });
    return;
  }

  if (req.method === 'GET' && req.url?.startsWith('/pipeline/status/')) {
    const sessionId = req.url.split('/').pop();
    if (sessionId) {
      loadSession(sessionId).then(state => {
        if (state) {
          res.writeHead(200, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify(state));
        } else {
          res.writeHead(404);
          res.end(JSON.stringify({ error: "Session not found" }));
        }
      }).catch(err => {
        res.writeHead(500);
        res.end(JSON.stringify({ error: err.message }));
      });
      return;
    }
  }

  if (req.method === 'POST' && req.url?.startsWith('/pipeline/next/')) {
    const sessionId = req.url.split('/').pop();
    if (sessionId) {
      loadSession(sessionId).then(async state => {
        if (state) {
          const nextState = await orchestrator.next(state);
          res.writeHead(200, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify(nextState));
        } else {
          res.writeHead(404);
          res.end(JSON.stringify({ error: "Session not found" }));
        }
      }).catch(err => {
        res.writeHead(500);
        res.end(JSON.stringify({ error: err.message }));
      });
      return;
    }
  }

  if (req.method === 'POST' && (req.url === '/score_cart_target' || req.url === '/get_precomputed_matrix')) {
    let body = '';
    req.on('data', chunk => body += chunk.toString());
    req.on('end', async () => {
      try {
        const input = JSON.parse(body);
        const toolName = req.url!.slice(1);
        const result = executeTool(toolName, input);
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify(result));
      } catch (err: any) {
        res.writeHead(err.code === ErrorCode.InvalidParams ? 400 : 500, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: err.message }));
      }
    });
    return;
  }

  res.writeHead(404);
  res.end('Not found');
});

httpServer.listen(PORT, '0.0.0.0', () => {
  console.log(`Core MCP Server running on port ${PORT}`);
});

const transport = new StdioServerTransport();
server.connect(transport).catch((error) => {
  console.error("MCP server failed to start:", error);
});
