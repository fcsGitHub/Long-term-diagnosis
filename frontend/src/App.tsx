import { useState } from "react";
import {
  BrowserRouter,
  Routes,
  Route,
  Navigate,
  useNavigate,
  useLocation,
} from "react-router-dom";
import {
  ConfigProvider,
  App as AntApp,
  Layout,
  Menu,
  theme,
  Typography,
} from "antd";
import {
  MedicineBoxOutlined,
  TeamOutlined,
} from "@ant-design/icons";
import zhCN from "antd/locale/zh_CN";
import PatientList from "./pages/PatientList";
import PatientDetail from "./pages/PatientDetail";
import Analysis from "./pages/Analysis";
import Questions from "./pages/Questions";
import VisitEntry from "./pages/VisitEntry";

const { Sider, Header, Content } = Layout;
const { Title } = Typography;

const menuItems = [
  {
    key: "/patients",
    icon: <TeamOutlined />,
    label: "患者列表",
  },
];

function AppLayout() {
  const [collapsed, setCollapsed] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();

  const selectedKey = location.pathname.startsWith("/patients")
    ? "/patients"
    : location.pathname;

  return (
    <Layout style={{ minHeight: "100vh" }}>
      <Sider
        collapsible
        collapsed={collapsed}
        onCollapse={setCollapsed}
        theme="light"
        style={{ borderRight: "1px solid #f0f0f0" }}
      >
        <div
          style={{
            height: 64,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            borderBottom: "1px solid #f0f0f0",
            padding: "0 8px",
          }}
        >
          <MedicineBoxOutlined style={{ fontSize: 22, color: "#1677ff", flexShrink: 0 }} />
          {!collapsed && (
            <Title
              level={5}
              style={{
                margin: "0 0 0 8px",
                whiteSpace: "nowrap",
                overflow: "hidden",
                textOverflow: "ellipsis",
                fontSize: 13,
              }}
            >
              神经判读系统
            </Title>
          )}
        </div>
        <Menu
          mode="inline"
          selectedKeys={[selectedKey]}
          items={menuItems}
          onClick={({ key }) => navigate(key)}
          style={{ borderRight: 0 }}
        />
      </Sider>
      <Layout>
        <Header
          style={{
            background: "#fff",
            padding: "0 24px",
            borderBottom: "1px solid #f0f0f0",
            display: "flex",
            alignItems: "center",
          }}
        >
          <Title level={4} style={{ margin: 0 }}>
            神经系统疑难病辅助判读系统
          </Title>
        </Header>
        <Content
          style={{
            margin: 24,
            padding: 24,
            background: "#fff",
            borderRadius: 8,
          }}
        >
          <Routes>
            <Route path="/" element={<Navigate to="/patients" replace />} />
            <Route path="/patients" element={<PatientList />} />
            <Route path="/patients/:id" element={<PatientDetail />} />
            <Route path="/patients/:id/analysis" element={<Analysis />} />
            <Route path="/patients/:id/questions" element={<Questions />} />
            <Route path="/patients/:id/visits/new" element={<VisitEntry />} />
          </Routes>
        </Content>
      </Layout>
    </Layout>
  );
}

export default function App() {
  return (
    <BrowserRouter>
      <ConfigProvider
        locale={zhCN}
        theme={{
          algorithm: theme.defaultAlgorithm,
          token: {
            colorPrimary: "#1677ff",
            borderRadius: 6,
          },
        }}
      >
        <AntApp>
          <AppLayout />
        </AntApp>
      </ConfigProvider>
    </BrowserRouter>
  );
}
