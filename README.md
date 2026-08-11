# IEC 60870-5-104协议服务端模拟器

一个功能完整的IEC 60870-5-104协议服务端模拟器，支持通过JSON配置文件管理点表，具备压力测试功能。

## 功能特性

### 🔧 核心功能
- **完整的104协议栈实现**：支持APCI和ASDU的解析与组装
- **多类型数据点支持**：遥测、遥信、遥控、遥调数据类型
- **JSON配置文件**：灵活的点表配置管理
- **实时数据模拟**：自动数据变化和质量描述符管理
- **多客户端连接**：支持并发客户端连接

### 🚀 压力测试
- **多种测试模式**：标准测试套件和自定义测试
- **性能监控**：CPU、内存、网络流量监控
- **详细统计**：响应时间、成功率、吞吐量等指标
- **测试报告**：自动生成JSON格式的测试报告

### 📊 监控与统计
- **实时状态监控**：连接状态、数据点状态
- **性能统计**：消息收发统计、响应时间统计
- **系统监控**：CPU、内存使用率监控
- **彩色日志**：支持彩色输出的详细日志

## 项目结构

```
104_test/
├── main.py                    # 主程序入口
├── requirements.txt           # 依赖包
├── config/
│   └── points_config.json      # 点表配置文件示例
└── src/
    ├── __init__.py
    ├── protocol.py             # 104协议实现
    ├── server.py              # TCP服务端
    ├── data_manager.py        # 数据点管理
    ├── pressure_test.py       # 压力测试功能
    └── utils.py               # 工具函数
```

## 快速开始

### 1. 环境准备

```bash
# 创建虚拟环境
python -m venv .venv

# 激活虚拟环境
# Windows:
.venv\\Scripts\\activate
# Linux/macOS:
source .venv/bin/activate

# 安装依赖
pip install -r requirements.txt
```

### 2. 创建配置文件

```bash
# 创建示例配置文件
python main.py --config config/points_config.json --create-config
```

### 3. 启动服务端

```bash
# 启动服务端
python main.py --config config/points_config.json server

# 指定主机和端口
python main.py --host 192.168.1.100 --port 2404 --config config/points_config.json server

# 设置日志级别
python main.py --log-level DEBUG --config config/points_config.json server
```

### 4. 运行压力测试

```bash
# 运行标准测试套件
python main.py --config config/points_config.json test

# 运行自定义测试
python main.py --config config/points_config.json test --type custom --clients 20 --duration 120 --interval 0.5

# 查看服务状态
python main.py --config config/points_config.json status
```

## 配置文件格式

### 服务端配置
```json
{
  "server": {
    "host": "0.0.0.0",
    "port": 2404,
    "common_address": 1,
    "test_mode": true
  }
}
```

### 遥测点配置
```json
{
  "telemetry": [
    {
      "address": 1638401,
      "name": "温度1",
      "type": "float",
      "unit": "°C",
      "min_value": -50.0,
      "max_value": 150.0,
      "initial_value": 25.0,
      "simulate": true,
      "change_rate": 0.1
    }
  ]
}
```

### 遥信点配置
```json
{
  "teleindication": [
    {
      "address": 1638401,
      "name": "泵1运行状态",
      "type": "single",
      "initial_value": false,
      "simulate": true,
      "change_interval": 30
    }
  ]
}
```

### 遥控点配置
```json
{
  "telecontrol": [
    {
      "address": 1638401,
      "name": "泵1启停控制",
      "type": "single",
      "command_timeout": 5
    }
  ]
}
```

## 命令行参数

### 基本参数
- `--host`: 监听地址 (默认: 0.0.0.0)
- `--port`: 监听端口 (默认: 2404)
- `--common-address`: 公共地址 (默认: 1)
- `--config`: 配置文件路径 (必需)
- `--log-level`: 日志级别 (DEBUG/INFO/WARNING/ERROR)
- `--log-file`: 日志文件路径

### 子命令
- `server`: 启动服务端
  - `--create-config`: 创建示例配置文件
- `test`: 运行压力测试
  - `--type`: 测试类型 (standard/custom)
  - `--clients`: 客户端数量
  - `--duration`: 测试持续时间 (秒)
  - `--interval`: 消息发送间隔 (秒)
- `status`: 显示服务状态

## 压力测试

### 标准测试套件
包含5个标准测试：
1. **轻量级测试**: 5个客户端，30秒
2. **中等负载测试**: 20个客户端，60秒
3. **重负载测试**: 50个客户端，120秒
4. **连接数压力测试**: 100个客户端，60秒
5. **高频消息测试**: 10个客户端，0.1秒间隔

### 自定义测试
可以根据需要自定义测试参数：
- 客户端数量
- 测试持续时间
- 消息发送间隔
- 爬升时间

### 测试报告
测试完成后自动生成JSON格式的测试报告，包含：
- 测试配置信息
- 系统信息
- 详细的测试结果
- 统计汇总

## API参考

### 数据点管理
```python
from src.data_manager import DataManager

# 创建数据管理器
dm = DataManager("config/points_config.json")

# 获取数据点
point = dm.get_point(1638401)

# 更新数据点值
dm.update_point_value(1638401, 26.5)

# 执行遥控命令
dm.execute_control_command(1638401, True)
```

### 服务端控制
```python
from src.server import IEC104Server
from src.data_manager import DataManager

# 创建服务端
dm = DataManager("config/points_config.json")
server = IEC104Server(data_manager=dm)

# 启动服务端
await server.start()

# 停止服务端
await server.stop()
```

### 压力测试
```python
from src.pressure_test import StressTestSuite, TestConfig

# 创建测试套件
test_suite = StressTestSuite()

# 运行标准测试
results = await test_suite.run_standard_tests()

# 运行自定义测试
config = TestConfig(
    name="自定义测试",
    client_count=10,
    test_duration=60,
    message_interval=1.0
)
result = await test_suite.tester.run_test(config)
```

## 协议支持

### 支持的ASDU类型
- `M_SP_NA_1`: 单点信息
- `M_DP_NA_1`: 双点信息
- `M_ME_NC_1`: 测量值，短浮点数
- `C_IC_NA_1`: 总召唤命令
- `C_SC_NA_1`: 单点遥控命令
- `C_RD_NA_1`: 读命令

### 支持的帧类型
- **I格式**: 信息传输格式
- **S格式**: 计数格式
- **U格式**: 无计数格式 (STARTDT/STOPDT/TESTFR)

## 故障排除

### 常见问题

1. **端口被占用**
   - 检查端口是否被其他程序占用
   - 使用 `--port` 参数指定其他端口
   - 程序会自动查找可用端口

2. **配置文件错误**
   - 检查JSON格式是否正确
   - 验证必需字段是否存在
   - 使用 `--create-config` 创建示例配置

3. **连接问题**
   - 检查防火墙设置
   - 确认网络连接正常
   - 查看日志文件了解详细错误

### 日志调试
启用DEBUG级别日志获取详细信息：
```bash
python main.py --log-level DEBUG --config config/points_config.json server
```

## 开发和扩展

### 添加新的数据类型
1. 在 `data_manager.py` 中添加新的数据点类
2. 在 `protocol.py` 中添加对应的ASDU解析方法
3. 更新配置文件架构

### 自定义测试场景
1. 在 `pressure_test.py` 中添加新的测试配置
2. 实现自定义的测试逻辑
3. 添加对应的命令行参数

## 许可证

本项目基于MIT许可证开源。

## 贡献

欢迎提交Issue和Pull Request！

## 联系方式

如有问题或建议，请通过以下方式联系：
- 提交GitHub Issue
- 发送邮件至项目维护者