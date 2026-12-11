"use strict";

/* Firm PDF Workspace — vanilla JS, no build step.
   Flow: pick a tool → upload files (stored server-side so thumbnails work) →
   set options → run a job → poll/advance it → download the outputs. */

const state = {
  tools: [],
  groups: [],
  tool: null,
  batch: null,
  job: null,
  files: [],
  pages: new Set(),
  pagesByDoc: {},
  orderByDoc: {},
  rotations: {},
  dragFrom: null,
  gridDoc: null,
  pageOrder: [],
  preview: null,
  totalPages: 0,
  library: [],
  stats: {},
  health: null,
  openBatches: new Set(),
  timer: null,
  running: false,
  unlockPassword: "",
  passwordRetry: null,
};

const $ = (id) => document.getElementById(id);
