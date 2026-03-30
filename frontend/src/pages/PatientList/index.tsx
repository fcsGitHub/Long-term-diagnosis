import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Table, Input, Typography, Space, Tag } from "antd";
import type { ColumnsType } from "antd/es/table";
import { UserOutlined } from "@ant-design/icons";
import { getPatients } from "../../services/api";
import type { Patient } from "../../types";

const { Title } = Typography;
const { Search } = Input;

export default function PatientList() {
  const navigate = useNavigate();
  const [patients, setPatients] = useState<Patient[]>([]);
  const [filtered, setFiltered] = useState<Patient[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    getPatients()
      .then((data) => {
        setPatients(data.patients);
        setFiltered(data.patients);
      })
      .finally(() => setLoading(false));
  }, []);

  const handleSearch = (value: string) => {
    const keyword = value.trim().toLowerCase();
    setFiltered(
      keyword
        ? patients.filter((p) => p.name.toLowerCase().includes(keyword))
        : patients
    );
  };

  const columns: ColumnsType<Patient> = [
    {
      title: "姓名",
      dataIndex: "name",
      key: "name",
      render: (name: string) => (
        <Space>
          <UserOutlined style={{ color: "#1677ff" }} />
          <span style={{ fontWeight: 500 }}>{name}</span>
        </Space>
      ),
    },
    {
      title: "性别",
      dataIndex: "gender",
      key: "gender",
      width: 80,
      render: (gender: string) => (
        <Tag color={gender === "男" ? "blue" : "pink"}>{gender}</Tag>
      ),
    },
    {
      title: "年龄",
      dataIndex: "age",
      key: "age",
      width: 80,
      render: (age: number) => `${age} 岁`,
    },
    {
      title: "建档时间",
      dataIndex: "created_at",
      key: "created_at",
      render: (val: string) => new Date(val).toLocaleDateString("zh-CN"),
    },
  ];

  return (
    <Space direction="vertical" size="large" style={{ width: "100%" }}>
      <Space style={{ justifyContent: "space-between", width: "100%" }}>
        <Title level={4} style={{ margin: 0 }}>
          患者列表
        </Title>
        <Search
          placeholder="按姓名搜索"
          allowClear
          onSearch={handleSearch}
          onChange={(e) => handleSearch(e.target.value)}
          style={{ width: 240 }}
        />
      </Space>
      <Table<Patient>
        rowKey="id"
        columns={columns}
        dataSource={filtered}
        loading={loading}
        pagination={false}
        onRow={(record) => ({
          onClick: () => navigate(`/patients/${record.id}`),
          style: { cursor: "pointer" },
        })}
        locale={{ emptyText: "暂无患者数据" }}
      />
    </Space>
  );
}
