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
  x: number;
  y: number;
  battery_pct: number;
  status: string;
  current_task: string;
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
}

export interface SimState {
  simulation_label: string;
  running: boolean;
  tick: number;
  width: number;
  height: number;
  explored_pct: number;
  known_grid: number[][];
  robots: SimRobot[];
  survivors: SimSurvivor[];
  events: string[];
}

export interface IncidentAnalysisResponse {
  simulation_label: string;
  incident_id: string;
  model_used: string;
  analysis: {
    severity_level: string;
    incident_summary: string;
    survivor_likelihood: string;
    hazards_detected: string[];
    robot_assessments: {
      robot_id: string;
      health_status: string;
      recommended_action: string;
      priority: string;
    }[];
    recommended_swarm_orders: string[];
    confidence_score: number;
    uncertainty_notes: string;
  };
}
