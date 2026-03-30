import axios from "axios";
import type {
  Patient,
  PatientList,
  PatientTimeline,
  VisitList,
  VisitDiff,
  VisitCreate,
  ExaminationCreate,
  VisitResponse,
  FullAnalysisResult,
  QuestionItem,
} from "../types";

const api = axios.create({
  baseURL: "/api/v1",
  headers: {
    "Content-Type": "application/json",
  },
});

// Patients
export const getPatients = async (): Promise<PatientList> => {
  const response = await api.get<PatientList>("/patients");
  return response.data;
};

export const getPatient = async (id: string): Promise<Patient> => {
  const response = await api.get<Patient>(`/patients/${id}`);
  return response.data;
};

// Visits
export const getTimeline = async (patientId: string): Promise<PatientTimeline> => {
  const response = await api.get<PatientTimeline>(`/patients/${patientId}/timeline`);
  return response.data;
};

export const getVisits = async (patientId: string): Promise<VisitList> => {
  const response = await api.get<VisitList>(`/patients/${patientId}/visits`);
  return response.data;
};

export const getVisitDiff = async (
  patientId: string,
  visitId: string
): Promise<VisitDiff> => {
  const response = await api.get<VisitDiff>(
    `/patients/${patientId}/visits/${visitId}/diff`
  );
  return response.data;
};

export const createVisit = async (
  patientId: string,
  data: VisitCreate
): Promise<VisitResponse> => {
  const response = await api.post<VisitResponse>(
    `/patients/${patientId}/visits`,
    data
  );
  return response.data;
};

export const addExamination = async (
  patientId: string,
  visitId: string,
  data: ExaminationCreate
): Promise<void> => {
  await api.post(`/patients/${patientId}/visits/${visitId}/examinations`, data);
};

// Analysis
export const runAnalysis = async (patientId: string): Promise<FullAnalysisResult> => {
  const response = await api.post<FullAnalysisResult>(`/patients/${patientId}/analyze`);
  return response.data;
};

export const getLatestAnalysis = async (
  patientId: string
): Promise<FullAnalysisResult> => {
  const response = await api.get<FullAnalysisResult>(
    `/patients/${patientId}/analysis/latest`
  );
  return response.data;
};

// Questions
export const getQuestions = async (patientId: string): Promise<QuestionItem[]> => {
  const response = await api.get<{ questions: QuestionItem[]; total: number }>(
    `/patients/${patientId}/questions`
  );
  return response.data.questions;
};

export const updateQuestionStatus = async (
  patientId: string,
  questionId: string,
  status: string,
  doctorEdit?: string
): Promise<QuestionItem> => {
  const response = await api.patch<QuestionItem>(
    `/patients/${patientId}/questions/${questionId}`,
    { status, doctor_edit: doctorEdit }
  );
  return response.data;
};
