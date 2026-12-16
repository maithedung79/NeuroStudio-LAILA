/** System, hardware and learning payloads mirrored from src/neurostudio/api.py. */
import type { ComputeUsage } from '../computeFormat';

export interface QueueUsage {
  active: number;
  limit: number;
}

export interface SetupStatus {
  state: string;
  message?: string;
  profile?: string;
  log?: string[];
}

export interface BuildInfo {
  version: string;
  build_id: string;
  content_sha256: string;
  git_sha?: string | null;
}

export interface SystemStatus {
  version: string;
  build?: BuildInfo;
  progress?: { percent: number } | null;
  torch_version?: string | null;
  engine_profile?: string | null;
  engine_ready: boolean;
  engine_torch: boolean;
  engine_nlp: boolean;
  engine_peft?: boolean;
  data_directory: string | null;
  engine_python: string | null;
  worker_mode: 'process' | 'docker-cpu';
  worker_service: boolean;
  queue: QueueUsage;
  queue_position?: number | null;
  compute?: ComputeUsage | null;
  active_job?: string | null;
  disk_free_gb: number;
  setup: SetupStatus;
}

export interface GpuInfo {
  name?: string;
  [key: string]: unknown;
}

export interface HardwareInfo {
  gpus: GpuInfo[];
  recommended_profile: string;
  error: string | null;
}

export interface DoctorResult {
  engine_python?: string;
  device?: string;
  cuda_available?: boolean;
  cuda_device_count?: number;
  [key: string]: unknown;
}

export interface EnvironmentEntry {
  python: string;
  profile: string;
}

export interface EnvironmentHistory {
  previous?: EnvironmentEntry[];
  [key: string]: unknown;
}

export interface LessonProgress {
  [key: string]: unknown;
}

export type LearningProgressMap = Record<string, LessonProgress | undefined>;

export interface LocalUiState {
  last_project_id?: string;
  last_lesson_id?: string;
  project_labs?: Record<string, number>;
}

export interface Curriculum {
  [key: string]: unknown;
}
