import { useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import {
  Typography,
  Form,
  Input,
  DatePicker,
  Select,
  Button,
  Space,
  Card,
  Alert,
  Divider,
} from "antd";
import { PlusOutlined, DeleteOutlined, ArrowLeftOutlined } from "@ant-design/icons";
import dayjs from "dayjs";
import { createVisit, addExamination } from "../../services/api";
import type { ExaminationCreate } from "../../types";

const { Title } = Typography;
const { TextArea } = Input;

interface ExamRow {
  exam_type: string;
  result_text: string;
  exam_date: string;
}

interface FormValues {
  visit_date: dayjs.Dayjs;
  chief_complaint: string;
  present_illness?: string;
  family_history?: string;
  neurological_exam?: string;
}

const EXAM_TYPES = ["影像", "基因", "肌电图", "实验室", "其他"];

export default function VisitEntry() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [form] = Form.useForm<FormValues>();

  const [exams, setExams] = useState<ExamRow[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const addExamRow = () => {
    setExams((prev) => [
      ...prev,
      { exam_type: "", result_text: "", exam_date: "" },
    ]);
  };

  const removeExamRow = (index: number) => {
    setExams((prev) => prev.filter((_, i) => i !== index));
  };

  const updateExamRow = (index: number, field: keyof ExamRow, value: string) => {
    setExams((prev) =>
      prev.map((row, i) => (i === index ? { ...row, [field]: value } : row))
    );
  };

  const handleSubmit = async (values: FormValues) => {
    if (!id) return;
    try {
      setSaving(true);
      setError(null);

      const visitData = {
        visit_date: values.visit_date.format("YYYY-MM-DD"),
        chief_complaint: values.chief_complaint,
        present_illness: values.present_illness || undefined,
        family_history: values.family_history || undefined,
        neurological_exam: values.neurological_exam || undefined,
      };

      const visit = await createVisit(id, visitData);

      const validExams = exams.filter(
        (e) => e.exam_type && e.result_text && e.exam_date
      );
      for (const exam of validExams) {
        const examData: ExaminationCreate = {
          exam_type: exam.exam_type,
          result_text: exam.result_text,
          exam_date: exam.exam_date,
        };
        await addExamination(id, visit.id, examData);
      }

      navigate(`/patients/${id}`);
    } catch {
      setError("保存失败，请检查表单内容后重试");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div style={{ padding: 24, maxWidth: 800, margin: "0 auto" }}>
      <Space style={{ marginBottom: 16 }}>
        <Button
          icon={<ArrowLeftOutlined />}
          onClick={() => navigate(`/patients/${id}`)}
        >
          返回患者详情
        </Button>
      </Space>

      <Title level={4} style={{ marginBottom: 24 }}>
        新增随访记录
      </Title>

      {error && (
        <Alert
          type="error"
          message={error}
          closable
          onClose={() => setError(null)}
          style={{ marginBottom: 16 }}
        />
      )}

      <Card>
        <Form
          form={form}
          layout="vertical"
          onFinish={handleSubmit}
          requiredMark="optional"
        >
          <Form.Item
            label="就诊时间"
            name="visit_date"
            rules={[{ required: true, message: "请选择就诊时间" }]}
          >
            <DatePicker
              style={{ width: "100%" }}
              placeholder="选择就诊日期"
              disabledDate={(d) => d.isAfter(dayjs())}
            />
          </Form.Item>

          <Form.Item
            label="主诉"
            name="chief_complaint"
            rules={[{ required: true, message: "请填写主诉" }]}
          >
            <TextArea
              rows={3}
              placeholder="患者主要症状及持续时间，如：双手震颤加重3月..."
              maxLength={500}
              showCount
            />
          </Form.Item>

          <Form.Item label="现病史" name="present_illness">
            <TextArea
              rows={4}
              placeholder="本次就诊的现病史描述..."
              maxLength={2000}
              showCount
            />
          </Form.Item>

          <Form.Item label="家族史" name="family_history">
            <TextArea
              rows={3}
              placeholder="家族遗传病史..."
              maxLength={1000}
              showCount
            />
          </Form.Item>

          <Form.Item label="神经系统查体" name="neurological_exam">
            <TextArea
              rows={4}
              placeholder="肌力、感觉、反射、共济运动等检查所见..."
              maxLength={2000}
              showCount
            />
          </Form.Item>

          <Divider orientation="left">检查结果</Divider>

          {exams.map((exam, index) => (
            <Card
              key={index}
              size="small"
              style={{ marginBottom: 12, background: "#fafafa" }}
              extra={
                <Button
                  type="text"
                  danger
                  size="small"
                  icon={<DeleteOutlined />}
                  onClick={() => removeExamRow(index)}
                >
                  删除
                </Button>
              }
              title={`检查记录 ${index + 1}`}
            >
              <Space direction="vertical" style={{ width: "100%" }}>
                <Space style={{ width: "100%" }}>
                  <div style={{ flex: 1 }}>
                    <div style={{ marginBottom: 4, fontSize: 13 }}>检查类型</div>
                    <Select
                      style={{ width: 160 }}
                      placeholder="选择类型"
                      value={exam.exam_type || undefined}
                      onChange={(v) => updateExamRow(index, "exam_type", v)}
                      options={EXAM_TYPES.map((t) => ({ label: t, value: t }))}
                    />
                  </div>
                  <div style={{ flex: 1 }}>
                    <div style={{ marginBottom: 4, fontSize: 13 }}>检查日期</div>
                    <DatePicker
                      style={{ width: 180 }}
                      placeholder="选择日期"
                      disabledDate={(d) => d.isAfter(dayjs())}
                      onChange={(d) =>
                        updateExamRow(
                          index,
                          "exam_date",
                          d ? d.format("YYYY-MM-DD") : ""
                        )
                      }
                    />
                  </div>
                </Space>
                <div>
                  <div style={{ marginBottom: 4, fontSize: 13 }}>结果描述</div>
                  <TextArea
                    rows={3}
                    placeholder="检查结果文字描述..."
                    maxLength={1000}
                    showCount
                    value={exam.result_text}
                    onChange={(e) =>
                      updateExamRow(index, "result_text", e.target.value)
                    }
                  />
                </div>
              </Space>
            </Card>
          ))}

          <Button
            type="dashed"
            onClick={addExamRow}
            icon={<PlusOutlined />}
            style={{ width: "100%", marginBottom: 24 }}
          >
            添加检查结果
          </Button>

          <Form.Item style={{ marginBottom: 0 }}>
            <Space>
              <Button type="primary" htmlType="submit" loading={saving}>
                保存随访记录
              </Button>
              <Button onClick={() => navigate(`/patients/${id}`)}>取消</Button>
            </Space>
          </Form.Item>
        </Form>
      </Card>
    </div>
  );
}
