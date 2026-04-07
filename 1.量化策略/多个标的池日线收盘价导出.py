import baostock as bs
import pandas as pd
from datetime import datetime

# -------------------------- 配置参数 --------------------------
start_date = "2015-01-01"
end_date = "2025-12-31"
adjustflag = "2"  # 2为前复权
output_path = "D:\python\output"
timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
output_filename = f"CSI300_{timestamp}.xlsx"  # 文件名标注沪深300

# -------------------------- 第一步：获取最新沪深300成分股 --------------------------
# 初始化baostock
lg = bs.login()
print(f"登录返回：{lg.error_msg}")

# 获取沪深300成分股（最新调整的成分股）
rs_index = bs.query_component_stock(code="000300.SH")  # 沪深300指数代码
df_index = rs_index.get_data()

# 构建股票池：格式为 {股票代码: 股票名称}
# 注意：baostock返回的code是6位数字，需要补充市场前缀（sh/sz）
stock_pool = {}
for _, row in df_index.iterrows():
    stock_code = row["code"]
    stock_name = row["code_name"]
    # 判断市场（沪市60开头，深市00/30开头）
    if stock_code.startswith("60"):
        full_code = f"sh.{stock_code}"
    elif stock_code.startswith(("00", "30")):
        full_code = f"sz.{stock_code}"
    else:
        print(f"跳过未知市场的股票：{stock_code} {stock_name}")
        continue
    stock_pool[full_code] = stock_name

print(f"成功获取沪深300成分股数量：{len(stock_pool)}")

# -------------------------- 第二步：批量抓取成分股日收盘价 --------------------------
# 存储所有股票的收盘价数据
df_all = None

# 遍历成分股，逐个获取数据（加入进度提示）
for i, (stock_code, stock_name) in enumerate(stock_pool.items(), 1):
    print(f"正在获取 [{i}/{len(stock_pool)}] {stock_code} - {stock_name} 的数据...")

    # 获取日K线数据（仅取日期和前复权收盘价）
    rs = bs.query_history_k_data_plus(
        stock_code,
        "date,close",
        start_date=start_date,
        end_date=end_date,
        frequency="d",
        adjustflag=adjustflag
    )

    # 转为DataFrame
    df_stock = rs.get_data()
    if df_stock.empty:
        print(f"警告：{stock_name}({stock_code}) 无数据，跳过")
        continue

    # 转换收盘价为数值类型（处理异常值）
    df_stock["close"] = pd.to_numeric(df_stock["close"], errors="coerce")
    # 重命名列名为「股票名称+close」
    df_stock.rename(columns={"close": f"{stock_name}close"}, inplace=True)

    # 合并数据：以日期为键，外连接保留所有日期
    if df_all is None:
        df_all = df_stock
    else:
        df_all = pd.merge(df_all, df_stock, on="date", how="outer")

# 处理空数据情况
if df_all is None:
    print("错误：未获取到任何沪深300成分股数据！")
    bs.logout()
    exit()

# -------------------------- 第三步：数据整理 --------------------------
# 按日期排序
df_all.sort_values(by="date", inplace=True)
# 重置索引
df_all.reset_index(drop=True, inplace=True)

# 新增年份列（放在第二列）
df_all["年份"] = pd.to_datetime(df_all["date"]).dt.year
# 调整列顺序：日期 → 年份 → 各股票收盘价
cols = df_all.columns.tolist()
cols.remove("年份")
cols.insert(1, "年份")
df_all = df_all[cols]

# -------------------------- 第四步：数据导出 --------------------------
output_full_path = f"{output_path}/{output_filename}"
# 导出时忽略空值（也可根据需求用df_all.fillna(0)填充）
df_all.to_excel(output_full_path, index=False)
print(f"\n沪深300成分股数据已导出至：{output_full_path}")
print(f"数据时间范围：{start_date} 至 {end_date}")
print(f"包含股票数量：{len(stock_pool)}")

# 登出baostock
bs.logout()