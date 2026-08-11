"""
简单的104协议客户端测试脚本
用于测试服务端功能
"""

import asyncio
import socket
import struct
import time
import logging
from typing import Optional

# 设置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class Simple104Client:
    """简单的104协议客户端"""
    
    def __init__(self, host: str = '192.168.11.233', port: int = 2404):
        self.host = host
        self.port = port
        self.socket: Optional[socket.socket] = None
        self.send_seq = 0
        self.recv_seq = 0
    
    def connect(self) -> bool:
        """连接到服务端"""
        try:
            logger.info(f"正在连接到服务端: {self.host}:{self.port}")
            self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.socket.settimeout(10.0)
            
            # 尝试连接
            start_time = time.time()
            self.socket.connect((self.host, self.port))
            connect_time = time.time() - start_time
            
            logger.info(f"成功连接到服务端: {self.host}:{self.port} (耗时: {connect_time:.3f}秒)")
            return True
            
        except socket.timeout:
            logger.error(f"连接超时: {self.host}:{self.port}")
            return False
        except socket.gaierror as e:
            logger.error(f"DNS解析失败: {e}")
            return False
        except ConnectionRefusedError:
            logger.error(f"连接被拒绝: {self.host}:{self.port} - 服务端可能未启动或端口未开放")
            return False
        except Exception as e:
            logger.error(f"连接失败: {e}")
            return False
    
    def disconnect(self):
        """断开连接"""
        if self.socket:
            self.socket.close()
            self.socket = None
            logger.info("连接已断开")
    
    def test_connection(self) -> bool:
        """测试连接状态"""
        if not self.socket:
            logger.error("未连接到服务端")
            return False
        
        try:
            # 发送测试帧
            test_msg = bytes([0x68, 0x04, 0x43, 0x00, 0x00, 0x00])
            logger.info(f"发送测试帧: {test_msg.hex()}")
            
            self.socket.settimeout(3.0)
            self.socket.send(test_msg)
            
            response = self.socket.recv(1024)
            if response and len(response) >= 6:
                logger.info(f"收到测试响应: {response.hex()}")
                return True
            else:
                logger.error("未收到测试响应")
                return False
                
        except Exception as e:
            logger.error(f"连接测试失败: {e}")
            return False
    
    def send_startdt(self) -> bool:
        """发送启动数据传输命令"""
        try:
            # U格式: STARTDT激活
            startdt_msg = bytes([0x68, 0x04, 0x07, 0x00, 0x00, 0x00])
            logger.info(f"发送STARTDT激活: {startdt_msg.hex()}")
            
            # 发送STARTDT激活
            bytes_sent = self.socket.send(startdt_msg)
            logger.info(f"已发送 {bytes_sent} 字节")
            
            # 等待确认，设置较长的超时时间
            self.socket.settimeout(5.0)
            response = self.socket.recv(1024)
            
            if not response:
                logger.error("未收到STARTDT响应")
                return False
            
            logger.info(f"收到响应: {response.hex()}")
            
            # 检查响应格式
            if len(response) >= 6 and response[0] == 0x68:
                if response[2] == 0x0B:  # STARTDT确认 (0x07 | 0x04)
                    logger.info("收到STARTDT确认")
                    return True
                elif response[2] == 0x07:  # STARTDT激活
                    logger.warning("收到STARTDT激活而非确认")
                    return False
                else:
                    logger.error(f"收到未知的U格式响应: 0x{response[2]:02X}")
                    return False
            else:
                logger.error(f"收到无效响应格式: {response.hex()}")
                return False
                
        except socket.timeout:
            logger.error("等待STARTDT响应超时")
            return False
        except Exception as e:
            logger.error(f"STARTDT失败: {e}")
            return False
    
    def send_total_call(self) -> bool:
        """发送总召唤命令"""
        try:
            # 构建总召唤ASDU
            asdu_data = bytes([
                0x64,  # 总召唤命令类型标识
                0x01,  # VSQ: SQ=1, NUM=1
                0x06,  # COT: 激活
                0x00,  # 公共地址高字节
                0x01,  # 公共地址低字节
                0x00,  # 信息地址高字节
                0x00,  # 信息地址中字节
                0x00,  # 信息地址低字节
                0x14   # 总召唤限定词
            ])
            
            # 构建I格式帧
            i_format_msg = bytes([
                0x68,  # 启动字符
                len(asdu_data) + 4,  # 长度
                self.send_seq & 0xFF,  # 发送序号低字节
                (self.send_seq >> 8) & 0xFF,  # 发送序号高字节
                self.recv_seq & 0xFF,  # 接收序号低字节
                (self.recv_seq >> 8) & 0xFF,  # 接收序号高字节
            ]) + asdu_data
            
            self.socket.send(i_format_msg)
            logger.info("发送总召唤命令")
            self.send_seq = (self.send_seq + 1) % 32768
            
            # 等待响应
            response = self.socket.recv(4096)
            logger.info(f"收到响应: {response.hex()}")
            
            return True
        except Exception as e:
            logger.error(f"总召唤失败: {e}")
            return False
    
    def send_test_command(self) -> bool:
        """发送测试命令"""
        try:
            # 构建测试ASDU（读命令）
            asdu_data = bytes([
                0x66,  # 读命令类型标识
                0x01,  # VSQ: SQ=1, NUM=1
                0x05,  # COT: 请求
                0x00,  # 公共地址高字节
                0x01,  # 公共地址低字节
                0x00,  # 信息地址高字节
                0x18,  # 信息地址中字节 (1638401 = 0x00190001)
                0x01,  # 信息地址低字节
            ])
            
            # 构建I格式帧
            i_format_msg = bytes([
                0x68,  # 启动字符
                len(asdu_data) + 4,  # 长度
                self.send_seq & 0xFF,  # 发送序号低字节
                (self.send_seq >> 8) & 0xFF,  # 发送序号高字节
                self.recv_seq & 0xFF,  # 接收序号低字节
                (self.recv_seq >> 8) & 0xFF,  # 接收序号高字节
            ]) + asdu_data
            
            self.socket.send(i_format_msg)
            logger.info("发送测试命令")
            self.send_seq = (self.send_seq + 1) % 32768
            
            # 等待响应
            response = self.socket.recv(1024)
            logger.info(f"收到响应: {response.hex()}")
            
            return True
        except Exception as e:
            logger.error(f"测试命令失败: {e}")
            return False


async def test_server():
    """测试服务端功能"""
    client = Simple104Client()
    
    try:
        logger.info("=== 开始104协议连接测试 ===")
        
        # 连接服务端
        logger.info("步骤1: 连接到服务端")
        if not client.connect():
            logger.error("无法连接到服务端")
            return
        
        # 测试连接
        logger.info("步骤2: 测试连接状态")
        if not client.test_connection():
            logger.warning("连接测试失败，但继续尝试STARTDT")
        
        # 发送STARTDT
        logger.info("步骤3: 发送STARTDT激活")
        if not client.send_startdt():
            logger.error("STARTDT失败")
            return
        
        logger.info("STARTDT成功，数据传输已激活")
        
        # 等待一段时间
        await asyncio.sleep(1)
        
        # 发送总召唤
        logger.info("步骤4: 发送总召唤命令")
        if not client.send_total_call():
            logger.error("总召唤失败")
            return
        
        # 等待一段时间
        await asyncio.sleep(2)
        
        # 发送测试命令
        logger.info("步骤5: 发送测试命令")
        if not client.send_test_command():
            logger.error("测试命令失败")
            return
        
        logger.info("=== 所有测试完成 ===")
        
    except Exception as e:
        logger.error(f"测试异常: {e}")
    
    finally:
        client.disconnect()


def diagnose_network(host: str, port: int):
    """网络诊断功能"""
    print(f"\n=== 网络诊断: {host}:{port} ===")
    
    # 检查端口连通性
    try:
        import socket
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(3.0)
        result = sock.connect_ex((host, port))
        sock.close()
        
        if result == 0:
            print(f"✓ 端口 {port} 可访问")
        else:
            print(f"✗ 端口 {port} 不可访问 (错误代码: {result})")
            return False
    except Exception as e:
        print(f"✗ 端口检查失败: {e}")
        return False
    
    return True


def main():
    """主函数"""
    print("104协议服务端测试工具")
    print("=" * 40)
    
    # 目标服务器信息
    host = "192.168.11.233"
    port = 2404
    
    # 网络诊断
    if not diagnose_network(host, port):
        print("网络诊断失败，请检查服务端是否运行")
        return
    
    try:
        asyncio.run(test_server())
    except KeyboardInterrupt:
        print("\n测试被用户中断")
    except Exception as e:
        print(f"测试异常: {e}")


if __name__ == "__main__":
    main()