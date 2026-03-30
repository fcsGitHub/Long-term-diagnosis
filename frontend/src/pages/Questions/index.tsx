import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import {
  Typography,
  List,
  Button,
  Tag,
  Badge,
  Tabs,
  Modal,
  Input,
  Space,
  Alert,
  Spin,
  Tooltip,
  Empty,
} from "antd";
import {
  CheckOutlined,
  CloseOutlined,
  EditOutlined,
  ArrowLeftOutlined,
} from "@ant-design/icons";
import { getQuestions, updateQuestionStatus } from "../../services/api";
import type { QuestionItem } from "../../types";

const { Title, Text, Paragraph } = Typography;
const { TextArea } = Input;

const STATUS_LABEL: Record<string, string> = {
  pending: "待处理",
  adopted: "已采纳",
  ignored: "已忽略",
  edited: "已编辑",
};

const STATUS_COLOR: Record<string, string> = {
  pending: "default",
  adopted: "success",
  ignored: "error",
  edited: "processing",
};

const PRIORITY_COLOR = (p: number) => {
  if (p <= 1) return "#f5222d";
  if (p <= 2) return "#fa8c16";
  if (p <= 3) return "#fadb14";
  if (p <= 4) return "#52c41a";
  return "#8c8ffa";
};

const SOURCE_LABEL: Record<string, string> = {
  conflict: "冲突",
  gap: "缺失信息",
  evidence: "证据",
  consistency: "一致性",
};

export default function Questions() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  const [questions, setQuestions] = useState<QuestionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState("all");

  const [editModalOpen, setEditModalOpen] = useState(false);
  const [editingQuestion, setEditingQuestion] = useState<QuestionItem | null>(null);
  const [editText, setEditText] = useState("");
  const [editLoading, setEditLoading] = useState(false);

  useEffect(() => {
    if (!id) return;
    fetchQuestions();
  }, [id]);

  const fetchQuestions = async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await getQuestions(id!);
      const sorted = [...data].sort((a, b) => a.priority - b.priority);
      setQuestions(sorted);
    } catch {
      setError("加载追问列表失败，请重试");
    } finally {
      setLoading(false);
    }
  };

  const handleAdopt = async (q: QuestionItem) => {
    try {
      const updated = await updateQuestionStatus(id!, q.id, "adopted");
      setQuestions((prev) => prev.map((item) => (item.id === q.id ? updated : item)));
    } catch {
      setError("操作失败，请重试");
    }
  };

  const handleIgnore = async (q: QuestionItem) => {
    try {
      const updated = await updateQuestionStatus(id!, q.id, "ignored");
      setQuestions((prev) => prev.map((item) => (item.id === q.id ? updated : item)));
    } catch {
      setError("操作失败，请重试");
    }
  };

  const openEdit = (q: QuestionItem) => {
    setEditingQuestion(q);
    setEditText(q.doctor_edit || q.text);
    setEditModalOpen(true);
  };

  const handleEditSave = async () => {
    if (!editingQuestion) return;
    try {
      setEditLoading(true);
      const updated = await updateQuestionStatus(id!, editingQuestion.id, "edited", editText);
      setQuestions((prev) =>
        prev.map((item) => (item.id === editingQuestion.id ? updated : item))
      );
      setEditModalOpen(false);
      setEditingQuestion(null);
    } catch {
      setError("保存失败，请重试");
    } finally {
      setEditLoading(false);
    }
  };

  const filtered = questions.filter((q) => {
    if (activeTab === "all") return true;
    return q.status === activeTab;
  });

  const tabItems = [
    { key: "all", label: `全部 (${questions.length})` },
    {
      key: "pending",
      label: `待处理 (${questions.filter((q) => q.status === "pending").length})`,
    },
    {
      key: "adopted",
      label: `已采纳 (${questions.filter((q) => q.status === "adopted").length})`,
    },
    {
      key: "ignored",
      label: `已忽略 (${questions.filter((q) => q.status === "ignored").length})`,
    },
  ];

  return (
    <div style={{ padding: 24, maxWidth: 900, margin: "0 auto" }}>
      <Space style={{ marginBottom: 16 }}>
        <Button
          icon={<ArrowLeftOutlined />}
          onClick={() => navigate(`/patients/${id}`)}
        >
          返回患者详情
        </Button>
      </Space>

      <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 8 }}>
        <Title level={4} style={{ margin: 0 }}>
          AI 追问管理
        </Title>
        <Tag color="blue">AI辅助建议，仅供参考</Tag>
      </div>
      <Text type="secondary" style={{ display: "block", marginBottom: 16 }}>
        以下追问由 AI 基于病历分析生成，医生可采纳、忽略或编辑后使用
      </Text>

      {error && (
        <Alert
          type="error"
          message={error}
          closable
          onClose={() => setError(null)}
          style={{ marginBottom: 16 }}
        />
      )}

      <Tabs
        activeKey={activeTab}
        onChange={setActiveTab}
        items={tabItems}
        style={{ marginBottom: 0 }}
      />

      <Spin spinning={loading}>
        {!loading && filtered.length === 0 ? (
          <Empty
            description={
              activeTab === "all" ? "暂无追问，请先运行 AI 分析" : "该状态下无追问"
            }
            style={{ padding: 48 }}
          />
        ) : (
          <List
            dataSource={filtered}
            renderItem={(q) => (
              <List.Item
                key={q.id}
                style={{
                  background: "#fff",
                  border: "1px solid #f0f0f0",
                  borderRadius: 8,
                  marginBottom: 12,
                  padding: "16px 20px",
                  opacity: q.status === "ignored" ? 0.5 : 1,
                }}
                actions={[
                  <Tooltip title="采纳此追问" key="adopt">
                    <Button
                      type="primary"
                      size="small"
                      icon={<CheckOutlined />}
                      disabled={q.status === "adopted"}
                      onClick={() => handleAdopt(q)}
                    >
                      采纳
                    </Button>
                  </Tooltip>,
                  <Tooltip title="忽略此追问" key="ignore">
                    <Button
                      danger
                      size="small"
                      icon={<CloseOutlined />}
                      disabled={q.status === "ignored"}
                      onClick={() => handleIgnore(q)}
                    >
                      忽略
                    </Button>
                  </Tooltip>,
                  <Tooltip title="编辑追问文本" key="edit">
                    <Button
                      size="small"
                      icon={<EditOutlined />}
                      onClick={() => openEdit(q)}
                    >
                      编辑
                    </Button>
                  </Tooltip>,
                ]}
              >
                <List.Item.Meta
                  avatar={
                    <Badge
                      count={q.priority}
                      style={{
                        backgroundColor: PRIORITY_COLOR(q.priority),
                        fontSize: 12,
                        minWidth: 24,
                        height: 24,
                        lineHeight: "24px",
                      }}
                    />
                  }
                  title={
                    <Space wrap>
                      <Text strong>
                        {q.doctor_edit && q.status === "edited"
                          ? q.doctor_edit
                          : q.text}
                      </Text>
                      <Tag color={STATUS_COLOR[q.status]}>
                        {STATUS_LABEL[q.status] || q.status}
                      </Tag>
                      {q.source_type && (
                        <Tag color="geekblue">
                          来源：{SOURCE_LABEL[q.source_type] || q.source_type}
                        </Tag>
                      )}
                    </Space>
                  }
                  description={
                    <Paragraph
                      type="secondary"
                      style={{ marginBottom: 0, marginTop: 4 }}
                    >
                      <Text type="secondary" style={{ fontSize: 12 }}>
                        📝 {q.rationale}
                      </Text>
                    </Paragraph>
                  }
                />
              </List.Item>
            )}
          />
        )}
      </Spin>

      <Modal
        title="编辑追问"
        open={editModalOpen}
        onOk={handleEditSave}
        onCancel={() => {
          setEditModalOpen(false);
          setEditingQuestion(null);
        }}
        confirmLoading={editLoading}
        okText="保存"
        cancelText="取消"
      >
        <div style={{ marginBottom: 12 }}>
          <Text type="secondary" style={{ fontSize: 12 }}>
            原始问题：{editingQuestion?.text}
          </Text>
        </div>
        <TextArea
          value={editText}
          onChange={(e) => setEditText(e.target.value)}
          rows={4}
          placeholder="修改问题文本..."
          maxLength={500}
          showCount
        />
      </Modal>
    </div>
  );
}
