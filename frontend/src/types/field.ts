export type SoilType = 'loam' | 'sandy' | 'clay' | 'silt' | 'sandy_loam' | 'clay_loam';

export type CropType =
  | 'corn'
  | 'wheat'
  | 'tomato'
  | 'potato'
  | 'soybean'
  | 'cotton'
  | 'alfalfa'
  | 'barley';

export type GrowthStage = 'initial' | 'development' | 'mid_season' | 'late_season';

export interface Field {
  id?: number;
  field_id: string;
  name: string;
  area_hectares: number;
  crop_type: CropType | string;
  growth_stage: GrowthStage | string;
  soil_type: SoilType | string;
  field_capacity: number;
  wilting_point: number;
  root_depth_m: number;
  mad_depletion_fraction: number;
  irrigation_flow_rate_lph?: number;
  application_efficiency?: number;
  is_active: boolean;
  region?: string;
  created_at?: string;
}

export interface CropMetadata {
  displayName: string;
  icon: string;
  color: string;
  bgColor: string;
  borderColor: string;
  optimalMoistureRange: [number, number];
}
