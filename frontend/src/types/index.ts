export interface Patient {
  id: string;
  name: string;
  gender: string;
  age: number;
  created_at: string;
}

export interface PatientList {
  patients: Patient[];
  total: number;
}

export interface VisitResponse {
  id: string;
  patient_id: string;
  visit_date: string;
  chief_complaint: string;
  present_illness: string | null;
  family_history: string | null;
  neurological_exam: string | null;
  scales: Record<string, unknown> | null;
  raw_notes: string | null;
  created_at: string;
}

export interface VisitList {
  visits: VisitResponse[];
  total: number;
}

export interface TimelineEntry {
  visit_id: string;
  visit_date: string;
  chief_complaint: string;
  summary: string;
  examination_count: number;
}

export interface PatientTimeline {
  patient_id: string;
  patient_name: string;
  visits: TimelineEntry[];
  total_visits: number;
}

export interface FieldChange {
  field_name: string;
  previous_value: string | null;
  current_value: string | null;
}

export interface VisitDiff {
  visit_id: string;
  previous_visit_id: string | null;
  changed_fields: FieldChange[];
  new_fields: string[];
}

export interface EvidenceItem {
  fact_text: string;
  category: string;
  confidence: number;
  source_visits: Array<{
    visit_id: string;
    visit_date: string;
    source_text: string;
  }>;
  evolution_note?: string;
}

export interface ConflictItem {
  id: string;
  patient_id: string;
  evidence_a: string;
  evidence_b: string;
  conflict_type: string;
  severity: string;
  explanation: string;
  source_visits: string[];
}

export interface GapItem {
  description: string;
  reason: string;
  priority: string;
  related_evidence: string[];
  suggested_source: string;
}

export interface QuestionItem {
  id: string;
  patient_id: string;
  text: string;
  priority: number;
  rationale: string;
  source_type: string;
  source_ids: string[];
  expected_answer_type: string;
  status: string;
  doctor_edit?: string;
  created_at: string;
}

export interface ExamRecommendationItem {
  exam_name: string;
  priority: string;
  trigger_rationale: string;
  related_gaps: string[];
  related_evidence: string[];
}

export interface ConsistencyItem {
  finding: string;
  status: string;
  previous_value: string;
  current_value: string;
  drift_evidence: string[];
  affected_visits: string[];
}

export interface FullAnalysisResult {
  patient_id: string;
  analysis_id: string;
  created_at: string;
  evidence: EvidenceItem[];
  conflicts: ConflictItem[];
  missing_info: GapItem[];
  questions: QuestionItem[];
  exam_recommendations: ExamRecommendationItem[];
  consistency: ConsistencyItem[];
  llm_provider: string;
  llm_model: string;
  ai_generated: boolean;
  disclaimer: string;
}

export interface VisitCreate {
  visit_date: string;
  chief_complaint: string;
  present_illness?: string;
  family_history?: string;
  neurological_exam?: string;
  scales?: Record<string, unknown>;
  raw_notes?: string;
}

export interface ExaminationCreate {
  exam_type: string;
  result_text: string;
  exam_date: string;
}
