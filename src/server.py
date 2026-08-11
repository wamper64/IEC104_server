"""
TCP服务端模块
处理104协议的TCP连接和通信
"""

import asyncio
import logging
import time
from typing import Dict, List, Optional, Callable
from dataclasses import dataclass

from .protocol import IEC104Protocol, ASDUType, APCIType, IEC104Frame, ASDUParser
from .data_manager import DataManager, PointType, Quality

logger = logging.getLogger(__name__)


@dataclass
class ClientInfo:
    """客户端信息"""
    client_id: str
    writer: asyncio.StreamWriter
    reader: asyncio.StreamReader
    remote_address: str
    connect_time: float
    last_activity: float
    send_seq: int = 0
    recv_seq: int = 0
    is_active: bool = True
    
    def update_activity(self):
        """更新最后活动时间"""
        self.last_activity = time.time()


class IEC104Server:
    """104协议服务端"""
    
    def __init__(self, host: str = '0.0.0.0', port: int = 2404, 
                 common_address: int = 1, data_manager: DataManager = None):
        self.host = host
        self.port = port
        self.common_address = common_address
        self.data_manager = data_manager or DataManager()
        self.protocol = IEC104Protocol()
        
        self.server: Optional[asyncio.Server] = None
        self.clients: Dict[str, ClientInfo] = {}
        self.client_counter = 0
        
        # 回调函数
        self.on_client_connected: Optional[Callable] = None
        self.on_client_disconnected: Optional[Callable] = None
        self.on_data_received: Optional[Callable] = None
        
        # 统计信息
        self.stats = {
            'total_connections': 0,
            'active_connections': 0,
            'messages_sent': 0,
            'messages_received': 0,
            'bytes_sent': 0,
            'bytes_received': 0,
            'start_time': time.time()
        }
        
        # 任务控制
        self.running = False
        self.tasks: List[asyncio.Task] = []
        
    async def start(self):
        """启动服务端"""
        if self.running:
            logger.warning("服务端已经在运行")
            return
        
        self.running = True
        self.server = await asyncio.start_server(
            self.handle_client,
            self.host,
            self.port
        )
        
        logger.info(f"104服务端启动成功，监听 {self.host}:{self.port}")
        
        # 启动数据模拟任务
        self.tasks.append(asyncio.create_task(self.data_simulation_task()))
        
        # 启动服务端
        async with self.server:
            await self.server.serve_forever()
    
    async def stop(self):
        """停止服务端"""
        if not self.running:
            return
        
        self.running = False
        
        # 关闭所有客户端连接
        for client_info in self.clients.values():
            try:
                client_info.writer.close()
                await client_info.writer.wait_closed()
            except:
                pass
        
        # 取消所有任务
        for task in self.tasks:
            task.cancel()
        
        # 关闭服务端
        if self.server:
            self.server.close()
            await self.server.wait_closed()
        
        logger.info("104服务端已停止")
    
    async def handle_client(self, reader: asyncio.StreamReader, 
                           writer: asyncio.StreamWriter):
        """处理客户端连接"""
        self.client_counter += 1
        client_id = f"client_{self.client_counter}"
        remote_address = writer.get_extra_info('peername')[0]
        
        client_info = ClientInfo(
            client_id=client_id,
            writer=writer,
            reader=reader,
            remote_address=remote_address,
            connect_time=time.time(),
            last_activity=time.time()
        )
        
        self.clients[client_id] = client_info
        self.stats['total_connections'] += 1
        self.stats['active_connections'] += 1
        
        logger.info(f"客户端连接: {client_id} ({remote_address})")
        
        # 调用连接回调
        if self.on_client_connected:
            await self.on_client_connected(client_info)
        
        try:
            # 发送启动确认
            await self.send_startdt_confirmation(client_info)
            
            # 处理客户端消息
            while self.running and client_info.is_active:
                try:
                    data = await asyncio.wait_for(
                        reader.read(1024), 
                        timeout=30.0
                    )
                    
                    if not data:
                        break
                    
                    # 处理接收到的数据
                    await self.handle_client_data(client_info, data)
                    
                except asyncio.TimeoutError:
                    # 检查连接是否还活跃
                    if time.time() - client_info.last_activity > 60:
                        logger.warning(f"客户端 {client_id} 超时断开")
                        break
                    
                    # 发送测试帧
                    await self.send_test_frame(client_info)
                    
                except Exception as e:
                    logger.error(f"处理客户端 {client_id} 数据时出错: {e}")
                    break
        
        except Exception as e:
            logger.error(f"客户端 {client_id} 连接异常: {e}")
        
        finally:
            # 清理客户端连接
            await self.cleanup_client(client_id)
    
    async def handle_client_data(self, client_info: ClientInfo, data: bytes):
        """处理客户端数据"""
        client_info.update_activity()
        self.stats['messages_received'] += 1
        self.stats['bytes_received'] += len(data)
        
        try:
            # 解析104协议帧
            frame = self.protocol.parse_frame(data)
            
            # 处理不同类型的帧
            if self.protocol.is_i_format(frame.apci):
                await self.handle_i_format_frame(client_info, frame)
            elif self.protocol.is_s_format(frame.apci):
                await self.handle_s_format_frame(client_info, frame)
            elif self.protocol.is_u_format(frame.apci):
                await self.handle_u_format_frame(client_info, frame)
            
            # 调用数据接收回调
            if self.on_data_received:
                await self.on_data_received(client_info, frame)
            
        except Exception as e:
            logger.error(f"解析客户端 {client_info} 数据时出错: {e}")
    
    async def handle_i_format_frame(self, client_info: ClientInfo, frame: IEC104Frame):
        """处理I格式帧"""
        if frame.asdu is None:
            return
        
        # 更新接收序号
        client_info.recv_seq = self.protocol.get_recv_seq(frame.apci)
        
        # 处理ASDU
        await self.handle_asdu(client_info, frame.asdu)
        
        # 发送S帧确认
        await self.send_s_frame(client_info)
    
    async def handle_s_format_frame(self, client_info: ClientInfo, frame: IEC104Frame):
        """处理S格式帧"""
        # 更新接收序号
        client_info.recv_seq = self.protocol.get_recv_seq(frame.apci)
    
    async def handle_u_format_frame(self, client_info: ClientInfo, frame: IEC104Frame):
        """处理U格式帧"""
        # 检查U格式类型
        if frame.apci.control_field1 == 0x07:  # STARTDT
            logger.info(f"客户端 {client_info} 请求启动数据传输")
            await self.send_startdt_confirmation(client_info)
        elif frame.apci.control_field1 == 0x13:  # STOPDT
            logger.info(f"客户端 {client_id} 请求停止数据传输")
            await self.send_stopdt_confirmation(client_info)
        elif frame.apci.control_field1 == 0x43:  # TESTFR
            logger.debug(f"客户端 {client_id} 发送测试帧")
            await self.send_test_confirmation(client_info)
    
    async def handle_asdu(self, client_info: ClientInfo, asdu):
        """处理ASDU"""
        # 根据类型标识处理不同的ASDU
        if asdu.type_id == ASDUType.C_IC_NA_1.value:
            # 总召唤
            await self.handle_total_call(client_info, asdu)
        elif asdu.type_id == ASDUType.C_SC_NA_1.value:
            # 单点遥控
            await self.handle_single_command(client_info, asdu)
        elif asdu.type_id == ASDUType.C_RD_NA_1.value:
            # 读命令
            await self.handle_read_command(client_info, asdu)
        else:
            logger.warning(f"未处理的ASDU类型: {asdu.type_id}")
    
    async def handle_total_call(self, client_info: ClientInfo, asdu):
        """处理总召唤"""
        logger.info(f"客户端 {client_info} 请求总召唤")
        
        # 发送总召唤确认
        confirmation_asdu = self.protocol.build_asdu(
            type_id=ASDUType.C_IC_NA_1.value,
            vsq=0x81,  # SQ=1, NUM=1
            cot=7,  # 激活确认
            common_address=self.common_address,
            data=bytes([0x14])  # 总召唤限定词
        )
        
        await self.send_frame(client_info, confirmation_asdu)
        
        # 发送所有数据点
        await self.send_all_points(client_info)
        
        # 发送总召唤结束
        end_asdu = self.protocol.build_asdu(
            type_id=ASDUType.C_IC_NA_1.value,
            vsq=0x81,  # SQ=1, NUM=1
            cot=10,  # 激活结束
            common_address=self.common_address,
            data=bytes([0x14])  # 总召唤限定词
        )
        
        await self.send_frame(client_info, end_asdu)
    
    async def handle_single_command(self, client_info: ClientInfo, asdu):
        """处理单点遥控命令"""
        try:
            # 解析遥控命令
            if len(asdu.data) < 4:
                logger.warning("遥控命令数据长度不足")
                return
            
            info_address = int.from_bytes(asdu.data[0:3], byteorder='big')
            command_data = ASDUParser.parse_single_command(asdu.data[3:], info_address)
            
            # 执行遥控命令
            success = self.data_manager.execute_control_command(
                info_address, 
                command_data['command']
            )
            
            # 发送响应
            if success:
                response_asdu = self.protocol.build_asdu(
                    type_id=ASDUType.C_SC_NA_1.value,
                    vsq=0x81,  # SQ=1, NUM=1
                    cot=7,  # 激活确认
                    common_address=self.common_address,
                    data=asdu.data
                )
                
                await self.send_frame(client_info, response_asdu)
                
                # 发送执行确认
                exec_asdu = self.protocol.build_asdu(
                    type_id=ASDUType.C_SC_NA_1.value,
                    vsq=0x81,  # SQ=1, NUM=1
                    cot=10,  # 激活结束
                    common_address=self.common_address,
                    data=asdu.data
                )
                
                await self.send_frame(client_info, exec_asdu)
                
                logger.info(f"执行遥控命令成功: {info_address}={command_data['command']}")
            else:
                logger.error(f"执行遥控命令失败: {info_address}")
                
        except Exception as e:
            logger.error(f"处理遥控命令时出错: {e}")
    
    async def handle_read_command(self, client_info: ClientInfo, asdu):
        """处理读命令"""
        try:
            if len(asdu.data) < 3:
                logger.warning("读命令数据长度不足")
                return
            
            info_address = int.from_bytes(asdu.data[0:3], byteorder='big')
            
            # 查找数据点
            point = self.data_manager.get_point(info_address)
            if point:
                # 发送数据点值
                await self.send_point_value(client_info, point)
            else:
                logger.warning(f"未找到数据点: {info_address}")
                
        except Exception as e:
            logger.error(f"处理读命令时出错: {e}")
    
    async def send_frame(self, client_info: ClientInfo, asdu):
        """发送I格式帧"""
        try:
            # 构建I格式帧
            frame_data = self.protocol.build_frame(
                asdu=asdu,
                frame_type=APCIType.I_FORMAT,
                send_seq=client_info.send_seq,
                recv_seq=client_info.recv_seq
            )
            
            # 发送数据
            client_info.writer.write(frame_data)
            await client_info.writer.drain()
            
            # 更新发送序号
            client_info.send_seq = (client_info.send_seq + 1) % 32768
            
            # 更新统计
            self.stats['messages_sent'] += 1
            self.stats['bytes_sent'] += len(frame_data)
            client_info.update_activity()
            
        except Exception as e:
            logger.error(f"发送帧到客户端 {client_info.client_id} 时出错: {e}")
            raise
    
    async def send_s_frame(self, client_info: ClientInfo):
        """发送S格式帧"""
        try:
            frame_data = self.protocol.build_frame(
                frame_type=APCIType.S_FORMAT,
                send_seq=client_info.send_seq,
                recv_seq=client_info.recv_seq
            )
            
            client_info.writer.write(frame_data)
            await client_info.writer.drain()
            
            self.stats['messages_sent'] += 1
            self.stats['bytes_sent'] += len(frame_data)
            client_info.update_activity()
            
        except Exception as e:
            logger.error(f"发送S帧到客户端 {client_info.client_id} 时出错: {e}")
    
    async def send_startdt_confirmation(self, client_info: ClientInfo):
        """发送启动数据传输确认"""
        try:
            frame_data = self.protocol.build_startdt_frame()
            
            client_info.writer.write(frame_data)
            await client_info.writer.drain()
            
            self.stats['messages_sent'] += 1
            self.stats['bytes_sent'] += len(frame_data)
            client_info.update_activity()
            
        except Exception as e:
            logger.error(f"发送启动确认到客户端 {client_info.client_id} 时出错: {e}")
    
    async def send_stopdt_confirmation(self, client_info: ClientInfo):
        """发送停止数据传输确认"""
        try:
            frame_data = self.protocol.build_stopdt_frame()
            
            client_info.writer.write(frame_data)
            await client_info.writer.drain()
            
            self.stats['messages_sent'] += 1
            self.stats['bytes_sent'] += len(frame_data)
            client_info.update_activity()
            
        except Exception as e:
            logger.error(f"发送停止确认到客户端 {client_info.client_id} 时出错: {e}")
    
    async def send_test_frame(self, client_info: ClientInfo):
        """发送测试帧"""
        try:
            frame_data = self.protocol.build_test_frame()
            
            client_info.writer.write(frame_data)
            await client_info.writer.drain()
            
            self.stats['messages_sent'] += 1
            self.stats['bytes_sent'] += len(frame_data)
            client_info.update_activity()
            
        except Exception as e:
            logger.error(f"发送测试帧到客户端 {client_info.client_id} 时出错: {e}")
    
    async def send_test_confirmation(self, client_info: ClientInfo):
        """发送测试确认帧"""
        try:
            frame_data = bytes([0x68, 0x04, 0x83, 0x00, 0x00, 0x00])
            
            client_info.writer.write(frame_data)
            await client_info.writer.drain()
            
            self.stats['messages_sent'] += 1
            self.stats['bytes_sent'] += len(frame_data)
            client_info.update_activity()
            
        except Exception as e:
            logger.error(f"发送测试确认到客户端 {client_info.client_id} 时出错: {e}")
    
    async def send_point_value(self, client_info: ClientInfo, point):
        """发送数据点值"""
        try:
            if point.type == PointType.TELEMETRY:
                # 发送遥测值
                data = ASDUParser.build_measured_value_short(
                    point.address, 
                    point.value, 
                    point.quality.value
                )
                
                asdu = self.protocol.build_asdu(
                    type_id=ASDUType.M_ME_NC_1.value,
                    vsq=0x81,  # SQ=1, NUM=1
                    cot=1,  # 周期、循环
                    common_address=self.common_address,
                    data=data
                )
                
                await self.send_frame(client_info, asdu)
                
            elif point.type == PointType.TELEINDICATION:
                # 发送遥信值
                data = ASDUParser.build_single_point_info(
                    point.address,
                    point.value,
                    point.quality.value
                )
                
                asdu = self.protocol.build_asdu(
                    type_id=ASDUType.M_SP_NA_1.value,
                    vsq=0x81,  # SQ=1, NUM=1
                    cot=1,  # 周期、循环
                    common_address=self.common_address,
                    data=data
                )
                
                await self.send_frame(client_info, asdu)
                
        except Exception as e:
            logger.error(f"发送数据点值时出错: {e}")
    
    async def send_all_points(self, client_info: ClientInfo):
        """发送所有数据点"""
        try:
            # 发送遥测点
            telemetry_points = self.data_manager.get_telemetry_points()
            for point in telemetry_points:
                await self.send_point_value(client_info, point)
                await asyncio.sleep(0.01)  # 避免发送过快
            
            # 发送遥信点
            teleindication_points = self.data_manager.get_teleindication_points()
            for point in teleindication_points:
                await self.send_point_value(client_info, point)
                await asyncio.sleep(0.01)  # 避免发送过快
            
        except Exception as e:
            logger.error(f"发送所有数据点时出错: {e}")
    
    async def send_changed_points(self, client_info: ClientInfo, since_time: float):
        """发送变化的数据点"""
        try:
            changed_points = self.data_manager.get_changed_points(since_time)
            for point in changed_points:
                await self.send_point_value(client_info, point)
                await asyncio.sleep(0.01)  # 避免发送过快
                
        except Exception as e:
            logger.error(f"发送变化数据点时出错: {e}")
    
    async def data_simulation_task(self):
        """数据模拟任务"""
        while self.running:
            try:
                # 模拟数据变化
                self.data_manager.simulate_all_changes()
                
                # 向所有客户端发送变化的数据
                current_time = time.time()
                for client_info in self.clients.values():
                    if client_info.is_active:
                        await self.send_changed_points(client_info, current_time - 1.0)
                
                await asyncio.sleep(1.0)  # 每秒更新一次
                
            except Exception as e:
                logger.error(f"数据模拟任务出错: {e}")
                await asyncio.sleep(5.0)  # 出错后等待5秒
    
    async def cleanup_client(self, client_id: str):
        """清理客户端连接"""
        if client_id in self.clients:
            client_info = self.clients[client_id]
            client_info.is_active = False
            
            try:
                client_info.writer.close()
                await client_info.writer.wait_closed()
            except:
                pass
            
            del self.clients[client_id]
            self.stats['active_connections'] -= 1
            
            logger.info(f"客户端 {client_id} 连接已断开")
            
            # 调用断开连接回调
            if self.on_client_disconnected:
                await self.on_client_disconnected(client_info)
    
    def get_stats(self) -> dict:
        """获取统计信息"""
        uptime = time.time() - self.stats['start_time']
        return {
            **self.stats,
            'uptime': uptime,
            'active_clients': len([c for c in self.clients.values() if c.is_active])
        }
    
    def get_client_info(self) -> List[dict]:
        """获取客户端信息"""
        return [
            {
                'client_id': c.client_id,
                'remote_address': c.remote_address,
                'connect_time': c.connect_time,
                'last_activity': c.last_activity,
                'send_seq': c.send_seq,
                'recv_seq': c.recv_seq,
                'is_active': c.is_active
            }
            for c in self.clients.values()
        ]