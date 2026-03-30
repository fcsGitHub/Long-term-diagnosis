import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import {
  Typography,
  Descriptions,
  Timeline,
  Select,
  Table,
  Tag,
  Space,
  Button,
  Card,
  Spin,
  Alert,
  Divider,
} from "antd";
import type { ColumnsType } from "antd/es/table";
import {
  ClockCircleOutlined,
  DiffOutlined,
  PlusOutlined,
} from "@ant-design/icons";
import { getPatient, getTimeline, getVisitDiff } from "../../services/api";
import type { Patient, PatientTimeline, TimelineEntry, VisitDiff, FieldChange } from "../../types";

const { Title, Text } = Typography;

const FIELD_LABELS: Record<string, string> = {
  chief_complaint: "主诉",
  present_illness: "现病史",
  family_history: "家族史",
  neurological_exam: "神经系统查体",
  raw_notes: "补充记录",
};

export default function PatientDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [patient, setPatient] = useState<Patient | null>(null);
  const [timeline, setTimeline] = useState<PatientTimeline | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [selectedVisitId, setSelectedVisitId] = useState<string | null>(null);
  const [diff, setDiff] = useState<VisitDiff | null>(null);
  const [diffLoading, setDiffLoading] = useState(false);

  useEffect(() => {
    if (!id) return;
    Promise.all([getPatient(id), getTimeline(id)])
      .then(([p, t]) => {
        setPatient(p);
        setTimeline(t);
      })
      .catch(() => setError("加载患者数据失败"))
      .finally(() => setLoading(false));
  }, [id]);

  const handleVisitSelect = async (visitId: string) => {
    if (!id) return;
    setSelectedVisitId(visitId);
    setDiffLoading(true);
    try {
      const d = await getVisitDiff(id, visitId);
      setDiff(d);
    } catch {
      setDiff(null);
    } finally {
      setDiffLoading(false);
    }
  };

  const diffColumns: ColumnsType<FieldChange> = [
    {
      title: "字段",
      dataIndex: "field_name",
      key: "field_name",
      width: 140,
      render: (name: string) => FIELD_LABELS[name] ?? name,
    },
    {
      title: "前次记录",
      dataIndex: "previous_value",
      key: "previous_value",
      render: (val: string | null) => (
        <Text type="secondary" style={{ whiteSpace: "pre-wrap" }}>
          {val ?? "—"}
        </Text>
      ),
    },
    {
      title: "本次记录",
      dataIndex: "current_value",
      key: "current_value",
      render: (val: string | null) => (
        <Text style={{ whiteSpace: "pre-wrap", color: "#1677ff" }}>
          {val ?? "—"}
        </Text>
      ),
    },
  ];

  if (loading) {
    return (
      <div style={{ textAlign: "center", padding: 80 }}>
        <Spin size="large" />
      </div>
    );
  }

  if (error || !patient || !timeline) {
    return <Alert type="error" message={error ?? "患者数据不存在"} />;
  }

  const visitOptions = timeline.visits.map((v: TimelineEntry) => ({
    value: v.visit_id,
    label: `${v.visit_date} — ${v.chief_complaint.slice(0, 30)}`,
  }));

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      <Space style={{ justifyContent: "space-between", width: "100%" }}>
        <Title level={4} style={{ margin: 0 }}>
          患者详情
        </Title>
        <Button
          type="primary"
          icon={<PlusOutlined />}
          onClick={() => navigate(`/patients/${id}/visits/new`)}
        >
          新增随访
        </Button>
      </Space>

      <Card>
        <Descriptions title="基本信息" bordered size="small" column={3}>
          <Descriptions.Item label="姓名">{patient.name}</Descriptions.Item>
          <Descriptions.Item label="性别">
            <Tag color={patient.gender === "男" ? "blue" : "pink"}>
              {patient.gender}
            </Tag>
          </Descriptions.Item>
          <Descriptions.Item label="年龄">{patient.age} 岁</Descriptions.Item>
          <Descriptions.Item label="建档时间">
            {new Date(patient.created_at).toLocaleDateString("zh-CN")}
          </Descriptions.Item>
          <Descriptions.Item label="随访次数">
            {timeline.total_visits} 次
          </Descriptions.Item>
          <Descriptions.Item label="操作">
            <Space>
              <Button
                size="small"
                onClick={() => navigate(`/patients/${id}/analysis`)}
              >
                查看分析
              </Button>
              <Button
                size="small"
                onClick={() => navigate(`/patients/${id}/questions`)}
              >
                追问管理
              </Button>
            </Space>
          </Descriptions.Item>
        </Descriptions>
      </Card>

      <Card
        title={
          <Space>
            <ClockCircleOutlined />
            <span>随访时间线</span>
            <Text type="secondary">（共 {timeline.total_visits} 次随访）</Text>
          </Space>
        }
      >
        {timeline.visits.length === 0 ? (
          <Text type="secondary">暂无随访记录</Text>
        ) : (
          <Timeline
            mode="left"
            items={timeline.visits.map((v: TimelineEntry) => ({
              label: v.visit_date,
              children: (
                <div>
                  <Text strong>{v.chief_complaint}</Text>
                  {v.summary && v.summary !== v.chief_complaint && (
                    <div>
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        {v.summary}
                      </Text>
                    </div>
                  )}
                  {v.examination_count > 0 && (
                    <div>
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        检查项目：{v.examination_count} 项
                      </Text>
                    </div>
                  )}
                </div>
              ),
            }))}
          />
        )}
      </Card>

      <Card
        title={
          <Space>
            <DiffOutlined />
            <span>随访对比</span>
          </Space>
        }
      >
        <Space direction="vertical" style={{ width: "100%" }}>
          <Select
            placeholder="选择随访记录查看变化"
            style={{ width: 400 }}
            options={visitOptions}
            onChange={handleVisitSelect}
            value={selectedVisitId}
          />

          {diffLoading && <Spin />}

          {diff && !diffLoading && (
            <>
              <Divider orientation="left">字段变化</Divider>
              {diff.changed_fields.length === 0 && diff.new_fields.length === 0 ? (
                <Text type="secondary">与前次随访相比无变化，或这是首次随访。</Text>
              ) : (
                <>
                  {diff.new_fields.length > 0 && (
                    <Space wrap>
                      <Text type="secondary">新增字段：</Text>
                      {diff.new_fields.map((f) => (
                        <Tag color="green" key={f}>
                          {FIELD_LABELS[f] ?? f}
                        </Tag>
                      ))}
                    </Space>
                  )}
                  {diff.changed_fields.length > 0 && (
                    <Table<FieldChange>
                      rowKey="field_name"
                      columns={diffColumns}
                      dataSource={diff.changed_fields}
                      pagination={false}
                      size="small"
                    />
                  )}
                </>
              )}
            </>
          )}
        </Space>
      </Card>
    </Space>
  );
}
