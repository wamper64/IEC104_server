"""
数据点管理模块
处理遥测、遥信、遥控、遥调等数据点的管理
"""

import json
import time
import random
import logging
from typing import Dict, List, Optional, Any, Union
from dataclasses import dataclass, asdict
from enum import Enum
from jsonschema import validate, ValidationError

logger = logging.getLogger(__name__)


class PointType(Enum):
    """数据点类型"""
    TELEMETRY = "telemetry"        # 遥测
    TELEINDICATION = "teleindication"  # 遥信
    TELECONTROL = "telecontrol"    # 遥控
    TELEADJUSTMENT = "teleadjustment"  # 遥调


class Quality(Enum):
    """质量描述符"""
    GOOD = 0
    RESERVED = 1
    TOP_RANGE = 2
    BOTTOM_RANGE = 3
    NO_VALID_DATA = 4
    TEMPORARILY_UNAVAILABLE = 5
    RESERVED6 = 6
    RESERVED7 = 7
    RESERVED8 = 8
    RESERVED9 = 9
    RESERVED10 = 10
    RESERVED11 = 11
    RESERVED12 = 12
    RESERVED13 = 13
    RESERVED14 = 14
    RESERVED15 = 15
    OVERRIDDEN = 16
    SUBSTITUTE = 17
    NON_TOPICAL = 18
    NON_CURRENT = 19
    INVALID = 20
    RESERVED21 = 21
    RESERVED22 = 22
    RESERVED23 = 23
    RESERVED24 = 24
    RESERVED25 = 25
    RESERVED26 = 26
    RESERVED27 = 27
    RESERVED28 = 28
    RESERVED29 = 29
    RESERVED30 = 30
    RESERVED31 = 31


@dataclass
class DataPoint:
    """数据点基类"""
    address: int
    name: str
    type: PointType
    value: Any
    quality: Quality = Quality.GOOD
    timestamp: float = 0.0
    simulate: bool = False
    last_change_time: float = 0.0
    
    def __post_init__(self):
        if self.timestamp == 0.0:
            self.timestamp = time.time()
        if self.last_change_time == 0.0:
            self.last_change_time = time.time()
    
    def update_value(self, new_value: Any, quality: Quality = None):
        """更新数据点值"""
        if self.value != new_value:
            self.value = new_value
            self.last_change_time = time.time()
        
        if quality is not None:
            self.quality = quality
        
        self.timestamp = time.time()
    
    def to_dict(self) -> Dict:
        """转换为字典"""
        return {
            'address': self.address,
            'name': self.name,
            'type': self.type.value,
            'value': self.value,
            'quality': self.quality.value,
            'timestamp': self.timestamp,
            'simulate': self.simulate,
            'last_change_time': self.last_change_time
        }


@dataclass
class TelemetryPoint(DataPoint):
    """遥测点"""
    unit: str = ""
    min_value: float = 0.0
    max_value: float = 100.0
    initial_value: float = 0.0
    change_rate: float = 0.1  # 变化率
    
    def __post_init__(self):
        super().__post_init__()
        self.type = PointType.TELEMETRY
        if self.value is None:
            self.value = self.initial_value
    
    def simulate_change(self):
        """模拟数据变化"""
        if not self.simulate:
            return
        
        # 随机变化
        change = random.uniform(-self.change_rate, self.change_rate)
        new_value = self.value + change
        
        # 限制在范围内
        new_value = max(self.min_value, min(self.max_value, new_value))
        
        # 随机设置质量（偶尔出现异常）
        if random.random() < 0.05:  # 5%概率异常
            quality = random.choice([Quality.NO_VALID_DATA, Quality.TEMPORARILY_UNAVAILABLE])
        else:
            quality = Quality.GOOD
        
        self.update_value(new_value, quality)


@dataclass
class TeleindicationPoint(DataPoint):
    """遥信点"""
    initial_value: bool = False
    change_interval: int = 30  # 变化间隔（秒）
    
    def __post_init__(self):
        super().__post_init__()
        self.type = PointType.TELEINDICATION
        if self.value is None:
            self.value = self.initial_value
    
    def simulate_change(self):
        """模拟状态变化"""
        if not self.simulate:
            return
        
        current_time = time.time()
        if current_time - self.last_change_time >= self.change_interval:
            # 切换状态
            new_value = not self.value
            quality = Quality.GOOD
            
            self.update_value(new_value, quality)


@dataclass
class TelecontrolPoint(DataPoint):
    """遥控点"""
    command_timeout: int = 5  # 命令超时时间（秒）
    command_received: bool = False
    command_time: float = 0.0
    
    def __post_init__(self):
        super().__post_init__()
        self.type = PointType.TELECONTROL
        self.simulate = False  # 遥控点不支持自动模拟
    
    def execute_command(self, command: bool) -> bool:
        """执行遥控命令"""
        current_time = time.time()
        
        # 检查是否有未完成的命令
        if self.command_received and current_time - self.command_time < self.command_timeout:
            logger.warning(f"遥控点 {self.name} 有未完成的命令")
            return False
        
        self.command_received = True
        self.command_time = current_time
        self.update_value(command)
        
        logger.info(f"遥控点 {self.name} 执行命令: {command}")
        return True
    
    def complete_command(self):
        """完成命令执行"""
        self.command_received = False
        self.command_time = 0.0


class DataManager:
    """数据管理器"""
    
    def __init__(self, config_file: str = None):
        self.points: Dict[int, DataPoint] = {}
        self.config_file = config_file
        self.config_schema = self._get_config_schema()
        
        if config_file:
            self.load_config(config_file)
    
    def _get_config_schema(self) -> Dict:
        """获取配置文件架构"""
        return {
            "type": "object",
            "properties": {
                "server": {
                    "type": "object",
                    "properties": {
                        "host": {"type": "string"},
                        "port": {"type": "integer", "minimum": 1, "maximum": 65535},
                        "common_address": {"type": "integer", "minimum": 1, "maximum": 65535},
                        "test_mode": {"type": "boolean"}
                    },
                    "required": ["host", "port", "common_address"]
                },
                "points": {
                    "type": "object",
                    "properties": {
                        "telemetry": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "address": {"type": "integer"},
                                    "name": {"type": "string"},
                                    "type": {"type": "string", "enum": ["float", "int"]},
                                    "unit": {"type": "string"},
                                    "min_value": {"type": "number"},
                                    "max_value": {"type": "number"},
                                    "initial_value": {"type": "number"},
                                    "simulate": {"type": "boolean"},
                                    "change_rate": {"type": "number"}
                                },
                                "required": ["address", "name", "type"]
                            }
                        },
                        "teleindication": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "address": {"type": "integer"},
                                    "name": {"type": "string"},
                                    "type": {"type": "string", "enum": ["single", "double"]},
                                    "initial_value": {"type": "boolean"},
                                    "simulate": {"type": "boolean"},
                                    "change_interval": {"type": "integer"}
                                },
                                "required": ["address", "name", "type"]
                            }
                        },
                        "telecontrol": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "address": {"type": "integer"},
                                    "name": {"type": "string"},
                                    "type": {"type": "string", "enum": ["single", "double"]},
                                    "command_timeout": {"type": "integer"}
                                },
                                "required": ["address", "name", "type"]
                            }
                        }
                    }
                }
            },
            "required": ["server", "points"]
        }
    
    def load_config(self, config_file: str):
        """加载配置文件"""
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            # 验证配置
            validate(config, self.config_schema)
            
            # 清空现有数据点
            self.points.clear()
            
            # 加载遥测点
            for point_config in config.get('points', {}).get('telemetry', []):
                point = TelemetryPoint(
                    address=point_config['address'],
                    name=point_config['name'],
                    value=point_config.get('initial_value', 0.0),
                    unit=point_config.get('unit', ''),
                    min_value=point_config.get('min_value', 0.0),
                    max_value=point_config.get('max_value', 100.0),
                    initial_value=point_config.get('initial_value', 0.0),
                    simulate=point_config.get('simulate', False),
                    change_rate=point_config.get('change_rate', 0.1)
                )
                self.points[point.address] = point
            
            # 加载遥信点
            for point_config in config.get('points', {}).get('teleindication', []):
                point = TeleindicationPoint(
                    address=point_config['address'],
                    name=point_config['name'],
                    value=point_config.get('initial_value', False),
                    initial_value=point_config.get('initial_value', False),
                    simulate=point_config.get('simulate', False),
                    change_interval=point_config.get('change_interval', 30)
                )
                self.points[point.address] = point
            
            # 加载遥控点
            for point_config in config.get('points', {}).get('telecontrol', []):
                point = TelecontrolPoint(
                    address=point_config['address'],
                    name=point_config['name'],
                    value=False,
                    command_timeout=point_config.get('command_timeout', 5)
                )
                self.points[point.address] = point
            
            logger.info(f"加载配置文件成功: {config_file}")
            logger.info(f"遥测点: {len([p for p in self.points.values() if isinstance(p, TelemetryPoint)])}")
            logger.info(f"遥信点: {len([p for p in self.points.values() if isinstance(p, TeleindicationPoint)])}")
            logger.info(f"遥控点: {len([p for p in self.points.values() if isinstance(p, TelecontrolPoint)])}")
            
        except FileNotFoundError:
            logger.error(f"配置文件不存在: {config_file}")
            raise
        except ValidationError as e:
            logger.error(f"配置文件格式错误: {e}")
            raise
        except Exception as e:
            logger.error(f"加载配置文件失败: {e}")
            raise
    
    def get_point(self, address: int) -> Optional[DataPoint]:
        """获取数据点"""
        return self.points.get(address)
    
    def get_points_by_type(self, point_type: PointType) -> List[DataPoint]:
        """根据类型获取数据点列表"""
        return [p for p in self.points.values() if p.type == point_type]
    
    def get_telemetry_points(self) -> List[TelemetryPoint]:
        """获取所有遥测点"""
        return [p for p in self.points.values() if isinstance(p, TelemetryPoint)]
    
    def get_teleindication_points(self) -> List[TeleindicationPoint]:
        """获取所有遥信点"""
        return [p for p in self.points.values() if isinstance(p, TeleindicationPoint)]
    
    def get_telecontrol_points(self) -> List[TelecontrolPoint]:
        """获取所有遥控点"""
        return [p for p in self.points.values() if isinstance(p, TelecontrolPoint)]
    
    def update_point_value(self, address: int, value: Any, quality: Quality = None) -> bool:
        """更新数据点值"""
        point = self.get_point(address)
        if point:
            point.update_value(value, quality)
            return True
        return False
    
    def execute_control_command(self, address: int, command: bool) -> bool:
        """执行遥控命令"""
        point = self.get_point(address)
        if isinstance(point, TelecontrolPoint):
            return point.execute_command(command)
        return False
    
    def simulate_all_changes(self):
        """模拟所有数据点的变化"""
        for point in self.points.values():
            if isinstance(point, (TelemetryPoint, TeleindicationPoint)):
                point.simulate_change()
    
    def get_changed_points(self, since_time: float) -> List[DataPoint]:
        """获取指定时间后发生变化的数据点"""
        return [p for p in self.points.values() if p.last_change_time > since_time]
    
    def get_point_status(self) -> Dict[str, Any]:
        """获取数据点状态统计"""
        total_points = len(self.points)
        telemetry_count = len(self.get_telemetry_points())
        teleindication_count = len(self.get_teleindication_points())
        telecontrol_count = len(self.get_telecontrol_points())
        
        quality_stats = {}
        for point in self.points.values():
            quality = point.quality.name
            quality_stats[quality] = quality_stats.get(quality, 0) + 1
        
        return {
            'total_points': total_points,
            'telemetry_points': telemetry_count,
            'teleindication_points': teleindication_count,
            'telecontrol_points': telecontrol_count,
            'quality_statistics': quality_stats
        }
    
    def export_config(self, output_file: str):
        """导出配置文件"""
        config = {
            'server': {
                'host': '0.0.0.0',
                'port': 2404,
                'common_address': 1,
                'test_mode': True
            },
            'points': {
                'telemetry': [],
                'teleindication': [],
                'telecontrol': []
            }
        }
        
        for point in self.points.values():
            point_dict = {
                'address': point.address,
                'name': point.name,
                'simulate': point.simulate
            }
            
            if isinstance(point, TelemetryPoint):
                point_dict.update({
                    'type': 'float',
                    'unit': point.unit,
                    'min_value': point.min_value,
                    'max_value': point.max_value,
                    'initial_value': point.initial_value,
                    'change_rate': point.change_rate
                })
                config['points']['telemetry'].append(point_dict)
            elif isinstance(point, TeleindicationPoint):
                point_dict.update({
                    'type': 'single',
                    'initial_value': point.initial_value,
                    'change_interval': point.change_interval
                })
                config['points']['teleindication'].append(point_dict)
            elif isinstance(point, TelecontrolPoint):
                point_dict.update({
                    'type': 'single',
                    'command_timeout': point.command_timeout
                })
                config['points']['telecontrol'].append(point_dict)
        
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
        
        logger.info(f"配置文件已导出: {output_file}")