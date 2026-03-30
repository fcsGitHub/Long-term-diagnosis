import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import {
  Typography,
  Button,
  Collapse,
  Tag,
  Space,
  List,
  Alert,
  Spin,
  Badge,
  Tooltip,
} from "antd";
import {
  BulbOutlined,
  WarningOutlined,
  QuestionCircleOutlined,
  ExperimentOutlined,
  CheckCircleOutlined,
  PlayCircleOutlined,
  InfoCircleOutlined,
} from "@ant-design/icons";
import { runAnalysis, getLatestAnalysis } from "../../services/api";
import type {
  FullAnalysisResult,
  EvidenceItem,
  ConflictItem,
  GapItem,
  ExamRecommendationItem,
  ConsistencyItem,
} from "../../types";

const { Title, Text } = Typography;

const AI_TAG = (
  <Tooltip title="AI辅助建议，仅供参考，不替代临床诊断">
    <Tag color="blue" icon={<InfoCircleOutlined />}>
      AI辅助建议
    </Tag>
  </Tooltip>
);

const SEVERITY_COLOR: Record<string, string> = {
  high: "red",
  medium: "orange",
  low: "gold",
};

const PRIORITY_COLOR: Record<string, string> = {
  HIGH: "red",
  MEDIUM: "orange",
  LOW: "gold",
  high: "red",
  medium: "orange",
  low: "gold",
};

const CONSISTENCY_COLOR: Record<string, string> = {
  STABLE: "green",
  NEEDS_REVIEW: "orange",
  SIGNIFICANT_DRIFT: "red",
};

const CONSISTENCY_LABEL: Record<string, string> = {
  STABLE: "稳定",
  NEEDS_REVIEW: "需复核",
  SIGNIFICANT_DRIFT: "显著漂移",
};

export default function Analysis() {
  const { id } = useParams<{ id: string }>();
  const [result, setResult] = useState<FullAnalysisResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [initialLoading, setInitialLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    getLatestAnalysis(id)
      .then(setResult)
      .catch(() => {})
      .finally(() => setInitialLoading(false));
  }, [id]);

  const handleRunAnalysis = async () => {
    if (!id) return;
    setLoading(true);
    setError(null);
    try {
      const r = await runAnalysis(id);
      setResult(r);
    } catch {
      setError("分析失败，请检查后端服务是否正常，或LLM API配置是否正确。");
    } finally {
      setLoading(false);
    }
  };

  if (initialLoading) {
    return (
      <div style={{ textAlign: "center", padding: 80 }}>
        <Spin size="large" />
      </div>
    );
  }

  const collapseItems = result
    ? [
        {
          key: "evidence",
          label: (
            <Space>
              <BulbOutlined />
              <span>证据归并</span>
              <Badge count={result.evidence.length} showZero color="#1677ff" />
              {AI_TAG}
            </Space>
          ),
          children: (
            <List<EvidenceItem>
              dataSource={result.evidence}
              renderItem={(item) => (
                <List.Item>
                  <Space direction="vertical" style={{ width: "100%" }} size={2}>
                    <Space>
                      <Tag color="blue">{item.category}</Tag>
                      <Text strong>{item.fact_text}</Text>
                    </Space>
                    {item.source_visits.map((sv, i) => (
                      <Text
                        key={i}
                        type="secondary"
                        style={{ fontSize: 12, paddingLeft: 8 }}
                      >
                        来源：{sv.visit_date} — {sv.source_text}
                      </Text>
                    ))}
                    {item.evolution_note && (
                      <Text type="warning" style={{ fontSize: 12, paddingLeft: 8 }}>
                        演变：{item.evolution_note}
                      </Text>
                    )}
                  </Space>
                </List.Item>
              )}
            />
          ),
        },
        {
          key: "conflicts",
          label: (
            <Space>
              <WarningOutlined style={{ color: "#ff4d4f" }} />
              <span>冲突提示</span>
              <Badge count={result.conflicts.length} showZero color={result.conflicts.length > 0 ? "red" : "gray"} />
              {AI_TAG}
            </Space>
          ),
          children:
            result.conflicts.length === 0 ? (
              <Text type="secondary">未检测到明显冲突。</Text>
            ) : (
              <List<ConflictItem>
                dataSource={result.conflicts}
                renderItem={(item) => (
                  <List.Item>
                    <Space direction="vertical" style={{ width: "100%" }} size={2}>
                      <Space wrap>
                        <Tag color={SEVERITY_COLOR[item.severity] ?? "default"}>
                          {item.severity === "high" ? "高" : item.severity === "medium" ? "中" : "低"}严重度
                        </Tag>
                        <Tag>{item.conflict_type}</Tag>
                      </Space>
                      <Space wrap>
                        <Text type="danger">证据A：{item.evidence_a}</Text>
                        <Text type="secondary">vs</Text>
                        <Text type="warning">证据B：{item.evidence_b}</Text>
                      </Space>
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        {item.explanation}
                      </Text>
                    </Space>
                  </List.Item>
                )}
              />
            ),
        },
        {
          key: "missing_info",
          label: (
            <Space>
              <QuestionCircleOutlined />
              <span>缺失信息</span>
              <Badge count={result.missing_info.length} showZero color="#fa8c16" />
              {AI_TAG}
            </Space>
          ),
          children:
            result.missing_info.length === 0 ? (
              <Text type="secondary">未识别到明显缺失信息。</Text>
            ) : (
              <List<GapItem>
                dataSource={result.missing_info}
                renderItem={(item) => (
                  <List.Item>
                    <Space direction="vertical" style={{ width: "100%" }} size={2}>
                      <Space>
                        <Tag color={PRIORITY_COLOR[item.priority] ?? "default"}>
                          {item.priority}
                        </Tag>
                        <Text strong>{item.description}</Text>
                      </Space>
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        原因：{item.reason}
                      </Text>
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        建议来源：{item.suggested_source}
                      </Text>
                    </Space>
                  </List.Item>
                )}
              />
            ),
        },
        {
          key: "exams",
          label: (
            <Space>
              <ExperimentOutlined />
              <span>检查建议</span>
              <Badge count={result.exam_recommendations.length} showZero color="#52c41a" />
              {AI_TAG}
            </Space>
          ),
          children:
            result.exam_recommendations.length === 0 ? (
              <Text type="secondary">暂无检查建议。</Text>
            ) : (
              <List<ExamRecommendationItem>
                dataSource={result.exam_recommendations}
                renderItem={(item) => (
                  <List.Item>
                    <Space direction="vertical" style={{ width: "100%" }} size={2}>
                      <Space>
                        <Tag color={PRIORITY_COLOR[item.priority] ?? "default"}>
                          {item.priority}
                        </Tag>
                        <Text strong>{item.exam_name}</Text>
                      </Space>
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        触发理由：{item.trigger_rationale}
                      </Text>
                    </Space>
                  </List.Item>
                )}
              />
            ),
        },
        {
          key: "consistency",
          label: (
            <Space>
              <CheckCircleOutlined />
              <span>一致性校验</span>
              <Badge count={result.consistency.length} showZero color="#722ed1" />
              {AI_TAG}
            </Space>
          ),
          children:
            result.consistency.length === 0 ? (
              <Text type="secondary">一致性校验无异常或随访次数不足。</Text>
            ) : (
              <List<ConsistencyItem>
                dataSource={result.consistency}
                renderItem={(item) => (
                  <List.Item>
                    <Space direction="vertical" style={{ width: "100%" }} size={2}>
                      <Space>
                        <Tag color={CONSISTENCY_COLOR[item.status] ?? "default"}>
                          {CONSISTENCY_LABEL[item.status] ?? item.status}
                        </Tag>
                        <Text strong>{item.finding}</Text>
                      </Space>
                      <Space>
                        <Text type="secondary" style={{ fontSize: 12 }}>
                          前：{item.previous_value}
                        </Text>
                        <Text type="secondary">→</Text>
                        <Text style={{ fontSize: 12, color: "#1677ff" }}>
                          现：{item.current_value}
                        </Text>
                      </Space>
                      {item.drift_evidence.map((e, i) => (
                        <Text key={i} type="secondary" style={{ fontSize: 12, paddingLeft: 8 }}>
                          · {e}
                        </Text>
                      ))}
                    </Space>
                  </List.Item>
                )}
              />
            ),
        },
      ]
    : [];

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      <Space style={{ justifyContent: "space-between", width: "100%" }}>
        <Title level={4} style={{ margin: 0 }}>
          分析仪表盘
        </Title>
        <Button
          type="primary"
          icon={<PlayCircleOutlined />}
          loading={loading}
          onClick={handleRunAnalysis}
        >
          {loading ? "分析中…" : "开始分析"}
        </Button>
      </Space>

      {error && (
        <Alert type="error" message={error} closable onClose={() => setError(null)} />
      )}

      {!result && !loading && (
        <Alert
          type="info"
          message={'点击"开始分析"按钮，系统将自动整合所有随访记录进行AI辅助判读。'}
          showIcon
        />
      )}

      {loading && (
        <div style={{ textAlign: "center", padding: 40 }}>
          <Spin size="large" tip="AI正在分析患者记录，请稍候…" />
        </div>
      )}

      {result && !loading && (
        <>
          <Space>
            <Text type="secondary">
              分析时间：{new Date(result.created_at).toLocaleString("zh-CN")}
            </Text>
            {result.llm_model && (
              <Tag>{result.llm_model}</Tag>
            )}
            <Tag color="blue" icon={<InfoCircleOutlined />}>
              {result.disclaimer}
            </Tag>
          </Space>
          <Collapse
            defaultActiveKey={["evidence", "conflicts"]}
            items={collapseItems}
          />
        </>
      )}
    </Space>
  );
}
