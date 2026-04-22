"""
模拟飞书 Webhook 事件的测试脚本
用于在本地验证 Webhook 处理逻辑
"""
import asyncio
import httpx
import json
import time

BASE_URL = "http://localhost:8000"


async def simulate_start_recording():
    """模拟用户发送 /开始记录"""
    payload = {
        "schema": "2.0",
        "header": {
            "event_type": "im.message.receive_v1",
            "event_id": "test_001",
        },
        "event": {
            "sender": {
                "sender_id": {
                    "user_id": "test_user_001",
                    "open_id": "ou_test_open_id_001",
                }
            },
            "message": {
                "message_type": "text",
                "create_time": str(int(time.time() * 1000)),
                "content": json.dumps({"text": "/开始记录"}),
            },
        },
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{BASE_URL}/webhook/feishu", json=payload)
        print(f"[/开始记录] 响应: {resp.status_code} {resp.json()}")


async def simulate_keyword(keyword: str, delay_sec: int = 0):
    """模拟用户发送关键词"""
    await asyncio.sleep(delay_sec)

    payload = {
        "schema": "2.0",
        "header": {
            "event_type": "im.message.receive_v1",
            "event_id": f"test_kw_{keyword}",
        },
        "event": {
            "sender": {
                "sender_id": {
                    "user_id": "test_user_001",
                    "open_id": "ou_test_open_id_001",
                }
            },
            "message": {
                "message_type": "text",
                "create_time": str(int(time.time() * 1000)),
                "content": json.dumps({"text": keyword}),
            },
        },
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{BASE_URL}/webhook/feishu", json=payload)
        print(f"[关键词: {keyword}] 响应: {resp.status_code}")


async def simulate_minutes_completed(minutes_token: str = "mock_minutes_token_001"):
    """模拟妙计完成事件"""
    payload = {
        "schema": "2.0",
        "header": {
            "event_type": "minutes.instance.status_changed",
            "event_id": "test_minutes_001",
        },
        "event": {
            "status": 4,
            "object_token": minutes_token,
            "owner_id": {
                "user_id": "test_user_001",
                "open_id": "ou_test_open_id_001",
            },
        },
    }

    async with httpx.AsyncClient() as client:
        resp = await client.post(f"{BASE_URL}/webhook/feishu", json=payload)
        print(f"[妙计完成] 响应: {resp.status_code} {resp.json()}")


async def run_full_simulation():
    """运行完整流程模拟"""
    print("=" * 60)
    print("开始模拟完整流程")
    print("=" * 60)

    print("\n1. 用户发送 /开始记录")
    await simulate_start_recording()
    await asyncio.sleep(1)

    print("\n2. 用户发送关键词")
    await simulate_keyword("预算")
    await asyncio.sleep(0.5)
    await simulate_keyword("API对接")
    await asyncio.sleep(0.5)
    await simulate_keyword("李四负责")

    print("\n3. 模拟妙计完成事件")
    await simulate_minutes_completed()

    print("\n✅ 模拟完成！请查看服务日志和飞书消息。")


if __name__ == "__main__":
    asyncio.run(run_full_simulation())
