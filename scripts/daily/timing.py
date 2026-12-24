"""区分子进程超时使用的单调时钟与包含系统休眠、校时的起止时间差。"""
import time


def start_timer():
    return time.monotonic(), time.time()


def elapsed(start):
    monotonic, wall = start
    runtime = time.monotonic() - monotonic
    total = time.time() - wall
    if abs(total - runtime) < 5:
        return f'{runtime:.0f}s'
    return (f'起止间隔 {total:.0f}s，单调时钟 {runtime:.0f}s，'
            f'差值 {total-runtime:+.0f}s，需核对休眠或校时')
