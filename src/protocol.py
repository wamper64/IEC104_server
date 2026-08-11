"""
IEC 60870-5-104协议实现模块
包含APCI和ASDU的解析与组装
"""

import struct
import logging
from enum import Enum
from typing import Dict, List, Optional, Tuple, Union
from dataclasses import dataclass

logger = logging.getLogger(__name__)


class APCIType(Enum):
    """APCI报文类型"""
    I_FORMAT = 0  # 信息传输格式
    S_FORMAT = 1  # 计数格式
    U_FORMAT = 2  # 无计数格式


class ASDUType(Enum):
    """ASDU类型标识"""
    M_SP_NA_1 = 1  # 单点信息
    M_DP_NA_1 = 3  # 双点信息
    M_ST_NA_1 = 5  # 步位置信息
    M_BO_NA_1 = 7  # 比特串
    M_ME_NA_1 = 9  # 测量值，规一化值
    M_ME_NB_1 = 11  # 测量值，标度化值
    M_ME_NC_1 = 13  # 测量值，短浮点数
    M_IT_NA_1 = 15  # 累计量
    C_IC_NA_1 = 100  # 总召唤命令
    C_CI_NA_1 = 101  # 计数量召唤命令
    C_RD_NA_1 = 102  # 读命令
    C_SC_NA_1 = 45  # 单点遥控命令
    C_DC_NA_1 = 46  # 双点遥控命令
    C_RC_NA_1 = 47  # 步调节遥控命令
    C_SE_NA_1 = 48  # 设定值命令，规一化值
    C_SE_NB_1 = 49  # 设定值命令，标度化值
    C_SE_NC_1 = 50  # 设定值命令，短浮点数


@dataclass
class APCI:
    """APCI结构"""
    start: int = 0x68  # 启动字符
    length: int = 0    # 长度
    control_field1: int = 0  # 控制域1
    control_field2: int = 0  # 控制域2
    control_field3: int = 0  # 控制域3
    control_field4: int = 0  # 控制域4


@dataclass
class ASDU:
    """ASDU结构"""
    type_id: int = 0
    vsq: int = 0
    cot: int = 0
    common_address: int = 0
    data: bytes = b''


@dataclass
class IEC104Frame:
    """104协议帧"""
    apci: APCI
    asdu: Optional[ASDU] = None


class IEC104Protocol:
    """104协议处理器"""
    
    def __init__(self):
        self.send_seq = 0
        self.recv_seq = 0
        self.max_send_seq = 32767  # 2^15 - 1
        self.max_recv_seq = 32767
        
    def parse_apci(self, data: bytes) -> Tuple[APCI, int]:
        """
        解析APCI头
        返回APCI对象和消耗的字节数
        """
        if len(data) < 6:
            raise ValueError("数据长度不足，无法解析APCI")
            
        if data[0] != 0x68:
            raise ValueError(f"无效的启动字符: 0x{data[0]:02x}")
            
        length = data[1]
        
        apci = APCI(
            start=data[0],
            length=length,
            control_field1=data[2],
            control_field2=data[3],
            control_field3=data[4],
            control_field4=data[5]
        )
        
        return apci, 6
        
    def build_apci(self, frame_type: APCIType, send_seq: int = 0, 
                   recv_seq: int = 0) -> APCI:
        """构建APCI"""
        if frame_type == APCIType.I_FORMAT:
            # I格式: 控制域1 = 发送序号低8位，控制域2 = 发送序号高8位
            # 控制域3 = 接收序号低8位，控制域4 = 接收序号高8位
            control_field1 = send_seq & 0xFF
            control_field2 = (send_seq >> 8) & 0xFF
            control_field3 = recv_seq & 0xFF
            control_field4 = (recv_seq >> 8) & 0xFF
        elif frame_type == APCIType.S_FORMAT:
            # S格式: 控制域1 = 0x01，控制域2 = 0x00
            # 控制域3 = 接收序号低8位，控制域4 = 接收序号高8位
            control_field1 = 0x01
            control_field2 = 0x00
            control_field3 = recv_seq & 0xFF
            control_field4 = (recv_seq >> 8) & 0xFF
        else:  # U_FORMAT
            # U格式: 根据不同功能设置控制域
            control_field1 = 0x03  # STARTDT
            control_field2 = 0x00
            control_field3 = 0x00
            control_field4 = 0x00
            
        apci = APCI(
            length=4,  # 控制域长度
            control_field1=control_field1,
            control_field2=control_field2,
            control_field3=control_field3,
            control_field4=control_field4
        )
        
        return apci
        
    def parse_asdu(self, data: bytes) -> ASDU:
        """解析ASDU"""
        if len(data) < 6:
            raise ValueError("数据长度不足，无法解析ASDU")
            
        type_id = data[0]
        vsq = data[1]
        cot = data[2]
        common_address = struct.unpack('>H', data[3:5])[0]
        
        asdu = ASDU(
            type_id=type_id,
            vsq=vsq,
            cot=cot,
            common_address=common_address,
            data=data[5:]
        )
        
        return asdu
        
    def build_asdu(self, type_id: int, vsq: int, cot: int, 
                   common_address: int, data: bytes) -> ASDU:
        """构建ASDU"""
        return ASDU(
            type_id=type_id,
            vsq=vsq,
            cot=cot,
            common_address=common_address,
            data=data
        )
        
    def parse_frame(self, data: bytes) -> IEC104Frame:
        """解析完整的104协议帧"""
        # 解析APCI
        apci, consumed = self.parse_apci(data)
        
        frame = IEC104Frame(apci=apci)
        
        # 判断帧类型
        if self.is_i_format(apci):
            # I格式，包含ASDU
            if len(data) > consumed:
                asdu_data = data[consumed:consumed + apci.length - 4]
                frame.asdu = self.parse_asdu(asdu_data)
                
        return frame
        
    def build_frame(self, asdu: Optional[ASDU] = None, 
                    frame_type: APCIType = APCIType.I_FORMAT,
                    send_seq: int = 0, recv_seq: int = 0) -> bytes:
        """构建104协议帧"""
        # 构建APCI
        apci = self.build_apci(frame_type, send_seq, recv_seq)
        
        # 计算总长度
        total_length = 6  # APCI长度
        if asdu:
            total_length += len(asdu.data) + 5  # ASDU头(5字节) + 数据
            
        apci.length = total_length - 2  # 减去启动字符和长度字段
        
        # 构建报文
        frame_data = bytes([
            apci.start,
            apci.length,
            apci.control_field1,
            apci.control_field2,
            apci.control_field3,
            apci.control_field4
        ])
        
        if asdu:
            # 添加ASDU
            asdu_data = bytes([
                asdu.type_id,
                asdu.vsq,
                asdu.cot,
                (asdu.common_address >> 8) & 0xFF,
                asdu.common_address & 0xFF
            ]) + asdu.data
            
            frame_data += asdu_data
            
        return frame_data
        
    def is_i_format(self, apci: APCI) -> bool:
        """判断是否为I格式帧"""
        return (apci.control_field1 & 0x01) == 0
        
    def is_s_format(self, apci: APCI) -> bool:
        """判断是否为S格式帧"""
        return (apci.control_field1 & 0x03) == 1
        
    def is_u_format(self, apci: APCI) -> bool:
        """判断是否为U格式帧"""
        return (apci.control_field1 & 0x03) == 3
        
    def get_send_seq(self, apci: APCI) -> int:
        """获取发送序号"""
        return ((apci.control_field2 & 0xFF) << 8) | (apci.control_field1 & 0xFF)
        
    def get_recv_seq(self, apci: APCI) -> int:
        """获取接收序号"""
        return ((apci.control_field4 & 0xFF) << 8) | (apci.control_field3 & 0xFF)
        
    def increment_send_seq(self):
        """递增发送序号"""
        self.send_seq = (self.send_seq + 1) % (self.max_send_seq + 1)
        
    def increment_recv_seq(self):
        """递增接收序号"""
        self.recv_seq = (self.recv_seq + 1) % (self.max_recv_seq + 1)
        
    def build_test_frame(self) -> bytes:
        """构建测试帧（U格式）"""
        apci = APCI(
            length=4,
            control_field1=0x83,  # TESTFR
            control_field2=0x00,
            control_field3=0x00,
            control_field4=0x00
        )
        
        return bytes([
            apci.start,
            apci.length,
            apci.control_field1,
            apci.control_field2,
            apci.control_field3,
            apci.control_field4
        ])
        
    def build_startdt_frame(self) -> bytes:
        """构建启动数据传输帧（U格式）"""
        apci = APCI(
            length=4,
            control_field1=0x07,  # STARTDT
            control_field2=0x00,
            control_field3=0x00,
            control_field4=0x00
        )
        
        return bytes([
            apci.start,
            apci.length,
            apci.control_field1,
            apci.control_field2,
            apci.control_field3,
            apci.control_field4
        ])
        
    def build_stopdt_frame(self) -> bytes:
        """构建停止数据传输帧（U格式）"""
        apci = APCI(
            length=4,
            control_field1=0x13,  # STOPDT
            control_field2=0x00,
            control_field3=0x00,
            control_field4=0x00
        )
        
        return bytes([
            apci.start,
            apci.length,
            apci.control_field1,
            apci.control_field2,
            apci.control_field3,
            apci.control_field4
        ])


class ASDUParser:
    """ASDU数据解析器"""
    
    @staticmethod
    def parse_single_point_info(data: bytes, info_address: int) -> Dict:
        """解析单点信息"""
        if len(data) < 1:
            raise ValueError("数据长度不足")
            
        value = data[0] & 0x01  # SPI (Single Point Information)
        quality = (data[0] >> 1) & 0x3F  # Quality descriptor
        
        return {
            'address': info_address,
            'value': bool(value),
            'quality': quality,
            'timestamp': None
        }
        
    @staticmethod
    def parse_measured_value_short(data: bytes, info_address: int) -> Dict:
        """解析短浮点数测量值"""
        if len(data) < 5:
            raise ValueError("数据长度不足")
            
        # 解析短浮点数（IEEE 754）
        value = struct.unpack('>f', data[0:4])[0]
        quality = data[4]
        
        return {
            'address': info_address,
            'value': value,
            'quality': quality,
            'timestamp': None
        }
        
    @staticmethod
    def parse_single_command(data: bytes, info_address: int) -> Dict:
        """解析单点遥控命令"""
        if len(data) < 1:
            raise ValueError("数据长度不足")
            
        sco = data[0] & 0x01  # Single Command state
        quality = (data[0] >> 1) & 0x3F  # Quality descriptor
        
        return {
            'address': info_address,
            'command': bool(sco),
            'quality': quality
        }
        
    @staticmethod
    def build_single_point_info(address: int, value: bool, 
                               quality: int = 0) -> bytes:
        """构建单点信息ASDU数据"""
        info_address_bytes = struct.pack('>I', address)[1:4]  # 3字节信息地址
        
        # 值和质量描述符
        value_byte = (1 if value else 0) | ((quality & 0x3F) << 1)
        
        return info_address_bytes + bytes([value_byte])
        
    @staticmethod
    def build_measured_value_short(address: int, value: float, 
                                  quality: int = 0) -> bytes:
        """构建短浮点数测量值ASDU数据"""
        info_address_bytes = struct.pack('>I', address)[1:4]  # 3字节信息地址
        
        # 短浮点数值
        value_bytes = struct.pack('>f', value)
        
        return info_address_bytes + value_bytes + bytes([quality])