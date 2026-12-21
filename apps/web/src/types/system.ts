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
  installation_profile?: 'tabular' | 'analysis' | 'cpu' | null;
  local_active_jobs?: number | null;
  engine_ready: boolean;
  engine_torch: boolean;
  engine_nlp: boolean;
  engine_peft?: boolean;
  data_directory: string | null;
  engine_python: string | null;
  worker_mode: 'process' | 'docker-cpu' | 'docker-gpu';
  accelerator_backend?: 'cpu' | 'cuda' | 'rocm' | 'xpu' | 'mps';
  gpu_memory_limit_mib?:number|null;
  gpu_fallback_reason?:string|null;
  gpu_compute?:ComputeUsage|null;
  worker_service: boolean;
  queue: QueueUsage;
  queue_position?: number | null;
  compute?: ComputeUsage | null;
  active_job?: string | null;
  disk_free_gb: number;
  setup: SetupStatus;
}

export interface GpuInfo {
  backend?:string;
  index?: number;
  name?: string;
  memory_mb?: number;
  driver?: string;
  [key: string]: unknown;
}

export interface HardwareInfo {
  gpus: GpuInfo[];
  recommended_profile: string;
  error: string | null;
}

export interface DoctorResult {
  accelerator_backend?:string;
  engine_python?: string;
  device?: string;
  device_name?: string;
  reason?: string;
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
  completed?: boolean;
  quiz_answer?: number;
  [key: string]: unknown;
}

export type LearningProgressMap = Record<string, LessonProgress | undefined>;

export interface LocalUiState {
  last_project_id?: string;
  last_lesson_id?: string;
  project_labs?: Record<string, number>;
}

export interface CurriculumSource {
  title: string;
  url: string;
}

export interface CurriculumLesson {
  id: string;
  title: string;
  title_en?: string;
  goal: string;
  goal_en?: string;
  requirements?: string;
  requirements_en?: string;
  offline_ready?: boolean;
  source: CurriculumSource;
  steps: string[];
  steps_en?: string[];
  template: string;
  question: string;
  question_en?: string;
  choices: string[];
  choices_en?: string[];
  correct: number;
  answer: string;
  answer_en?: string;
  code: string;
  exercise: string;
  exercise_en?: string;
}

export interface Curriculum {
  lessons?: CurriculumLesson[];
  [key: string]: unknown;
}
