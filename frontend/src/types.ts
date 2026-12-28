export interface LidarRay {
  x1: number;
  y1: number;
  x2: number;
  y2: number;
  hit: string;
}

export interface SimRobot {
  robot_id: string;
  role: "SCOUT" | "MEDIC_EXTRACTOR" | "COMMS_RELAY";
  connected: boolean;
  x: number;
  y: number;
  battery_pct: number;
  status: "ACTIVE" | "DEGRADED" | "LOW_BATTERY" | "OFFLINE";
  current_task: string;
  speed_mps: number;
  distance_travelled: number;
  mission_progress: number;
  sensor_status: string;
  assigned_mission_id: string | null;
  target: [number, number] | null;
  path: [number, number][];
  sensors: {
    thermal_c: number;
    gas_ppm: number;
    lidar_min_m: number;
    imu_tilt_deg: number;
    acoustic_db: number;
  };
  lidar_rays: LidarRay[];
}

export interface SimSurvivor {
  survivor_id: string;
  x: number;
  y: number;
  status: "UNDETECTED" | "DETECTED" | "ASSISTED";
  vital_signal: string;
  detected_tick?: number | null;
  assisted_tick?: number | null;
}

export interface SimEvent {
  timestamp: string;
  tick: number;
  actor: string;
  severity: "INFO" | "WARNING" | "CRITICAL";
  description: string;
  mission_ref?: string | null;
}

export interface EvidenceObservation {
  report_id: string;
  robot_id: string;
  timestamp_utc: string;
  tick: number;
  coordinates: [number, number];
  observation_type: string;
  confidence: number;
  sensor_source: string;
  summary: string;
  raw_data: Record<string, unknown>;
}

export interface MissionProposal {
  mission_id: string;
  mission_objective: string;
  mission_type: string;
  assigned_robot: string;
  target_coordinates: [number, number];
  estimated_path_length: number;
  battery_cost_estimate: number;
  risk_assessment: string;
  supporting_evidence: string[];
  ai_explanation: string;
  alternative_robot_options: {
    robot_id: string;
    role: string;
    total_score: number;
    estimated_path_length: number;
    estimated_battery_cost: number;
    breakdown: Record<string, number>;
  }[];
  approval_status: "PENDING" | "APPROVED" | "REJECTED" | "CANCELLED" | "EXECUTED" | "STALE";
  created_tick: number;
  created_at: string;
  decision_note: string;
}

export interface ScenarioMeta {
  name: string;
  seed: number;
  description: string;
}

export interface AnalyticsPoint {
  tick: number;
  explored_pct: number;
  survivors_detected: number;
  survivors_assisted: number;
  evidence_validation_rate: number;
  "SR-01_battery"?: number;
  "SR-02_battery"?: number;
  "SR-03_battery"?: number;
  "SR-01_distance"?: number;
  "SR-02_distance"?: number;
  "SR-03_distance"?: number;
}

export interface SimState {
  simulation_label: string;
  session_id?: string;
  persistence?: {
    storage_mode: string;
    project_id: string;
    detail: string;
  };
  scenario_id: string;
  scenarios: Record<string, ScenarioMeta>;
  running: boolean;
  emergency_stopped: boolean;
  speed_multiplier: number;
  tick: number;
  width: number;
  height: number;
  explored_pct: number;
  known_grid: number[][];
  hazard_zones: { x: number; y: number; ppm: number }[];
  robots: SimRobot[];
  survivors: SimSurvivor[];
  events: SimEvent[];
  evidence: EvidenceObservation[];
  evidence_validation_rate: number;
  proposals: MissionProposal[];
  analytics: {
    history: AnalyticsPoint[];
    gemini_latencies_ms: number[];
    evidence_validation_rate: number;
  };
}

export interface RecommendedObjective {
  objective: string;
  target_robot: string;
  target_x: number;
  target_y: number;
  mission_type: "ASSIST_SURVIVOR" | "EXPLORE_FRONTIER" | "VERIFY_SURVIVOR" | "RETURN_TO_BASE" | "REASSIGNMENT";
  priority: "LOW" | "MEDIUM" | "HIGH" | "IMMEDIATE";
  supporting_evidence_ids: string[];
}

export interface AdvancedIntelligenceResponse {
  simulation_label: string;
  model_used: string;
  latency_ms: number;
  cached: boolean;
  validated_evidence_ids: string[];
  rejected_evidence_ids: string[];
  intelligence: {
    incident_summary: string;
    situation_assessment: string;
    priority_ranking: string[];
    potential_survivor_locations: string[];
    risk_assessment: string;
    conflicting_sensor_observations: string[];
    recommended_objectives: RecommendedObjective[];
    alternative_strategies: string[];
    missing_information: string[];
    uncertainty_explanation: string;
    gemini_uncertainty_score: number;
    supporting_evidence_ids: string[];
  };
}

export interface CommanderQueryResponse {
  simulation_label: string;
  model_used: string;
  latency_ms: number;
  answer: string;
  tools_called: string[];
  validated_evidence_ids: string[];
  proposed_mission: MissionProposal | null;
}

export interface MultimodalMapResponse {
  simulation_label: string;
  model_used: string;
  latency_ms: number;
  multimodal_available: boolean;
  validated_against_grid: string[];
  analysis: {
    exploration_gaps: string[];
    blocked_corridors: string[];
    congested_areas: string[];
    alternative_search_strategies: string[];
    spatial_summary: string;
  };
}
