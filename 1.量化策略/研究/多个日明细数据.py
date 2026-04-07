import baostock as bs
import pandas as pd
from datetime import datetime
import platform

# -------------------------- 配置参数 --------------------------
start_date = "2015-01-01"
end_date = "2025-12-31"
adjustflag = "2"  # 2为前复权
timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
output_filename = f"multi{timestamp}.xlsx"


# 根据系统自动获取Downloads路径
def get_download_path():
    """根据系统类型返回对应的Downloads路径"""
    os_type = platform.system()
    if os_type == "Windows":
        return r"C:\Users\doe\Downloads"
    elif os_type == "Darwin":
        return r"/Users/doe/Downloads"
    else:
        return "./Downloads"
# 输出路径（自动适配系统）
output_path = get_download_path()
print(output_path)

# 股票池：股票代码 -> 股票名称
stock_pool = {
  "sz.000538": "云南白药"
, "sz.000568": "泸州老窖"
, "sz.000596": "古井贡酒"
, "sz.000617": "中油资本"
, "sz.000625": "长安汽车"
, "sz.000630": "铜陵有色"
, "sz.000651": "格力电器"
, "sz.000661": "长春高新"
, "sz.000708": "中信特钢"
, "sz.000725": "京东方A"
, "sz.000768": "中航西飞"
, "sz.000776": "广发证券"
, "sz.000786": "北新建材"
, "sz.000792": "盐湖股份"
, "sz.000807": "云铝股份"
, "sz.000858": "五粮液"
, "sz.000876": "新希望"
, "sz.000895": "双汇发展"
, "sz.000938": "紫光股份"
, "sz.000963": "华东医药"
, "sz.000975": "山金国际"
, "sz.000977": "浪潮信息"
, "sz.000983": "山西焦煤"
, "sz.000999": "华润三九"
, "sz.001391": "国货航"
, "sz.001965": "招商公路"
, "sz.001979": "招商蛇口"
, "sz.002001": "新和成"
, "sz.002027": "分众传媒"
, "sz.002028": "思源电气"
, "sz.002049": "紫光国微"
, "sz.002050": "三花智控"
, "sz.002074": "国轩高科"
, "sz.002142": "宁波银行"
, "sz.002179": "中航光电"
, "sz.002230": "科大讯飞"
, "sz.002236": "大华股份"
, "sz.002241": "歌尔股份"
, "sz.002252": "上海莱士"
, "sz.002304": "洋河股份"
, "sz.002311": "海大集团"
, "sz.002352": "顺丰控股"
, "sz.002371": "北方华创"
, "sz.002384": "东山精密"
, "sz.002415": "海康威视"
, "sz.002422": "科伦药业"
, "sz.002459": "晶澳科技"
, "sz.002460": "赣锋锂业"
, "sz.002463": "沪电股份"
, "sz.002466": "天齐锂业"
, "sz.002475": "立讯精密"
, "sz.002493": "荣盛石化"
, "sz.002594": "比亚迪"
, "sz.002600": "领益智造"
, "sz.002601": "龙佰集团"
, "sz.002625": "光启技术"
, "sz.002648": "卫星化学"
, "sz.002709": "天赐材料"
, "sz.002714": "牧原股份"
, "sz.002736": "国信证券"
, "sz.002916": "深南电路"
, "sz.002920": "德赛西威"
, "sz.002938": "鹏鼎控股"
, "sz.003816": "中国广核"
, "sz.300014": "亿纬锂能"
, "sz.300015": "爱尔眼科"
, "sz.300033": "同花顺"
, "sz.300059": "东方财富"
, "sz.300122": "智飞生物"
, "sz.300124": "汇川技术"
, "sz.300251": "光线传媒"
, "sz.300274": "阳光电源"
, "sz.300308": "中际旭创"
, "sz.300316": "晶盛机电"
, "sz.300347": "泰格医药"
, "sz.300394": "天孚通信"
, "sz.300408": "三环集团"
, "sz.300413": "芒果超媒"
, "sz.300418": "昆仑万维"
, "sz.300433": "蓝思科技"
, "sz.300442": "润泽科技"
, "sz.300476": "胜宏科技"
, "sz.300498": "温氏股份"
, "sz.300502": "新易盛"
, "sz.300628": "亿联网络"
, "sz.300661": "圣邦股份"
, "sz.300750": "宁德时代"
, "sz.300759": "康龙化成"
, "sz.300760": "迈瑞医疗"
, "sz.300782": "卓胜微"
, "sz.300803": "指南针"
, "sz.300832": "新产业"
, "sz.300866": "安克创新"
, "sz.300896": "爱美客"
, "sz.300979": "华利集团"
, "sz.300999": "金龙鱼"
, "sz.301236": "软通动力"
, "sz.301269": "华大九天"
, "sz.302132": "中航成飞"

}

# -------------------------- 数据获取 --------------------------
# 初始化baostock
lg = bs.login()
print(f"登录返回：{lg.error_msg}")

# 存储所有股票的收盘价数据
df_all = None

for stock_code, stock_name in stock_pool.items():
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
    # 转换收盘价为数值类型
    df_stock["close"] = pd.to_numeric(df_stock["close"], errors="coerce")
    # 重命名列名为股票名称
    df_stock.rename(columns={"close": f"{stock_name}"}, inplace=True)

    # 合并数据：以日期为键
    if df_all is None:
        df_all = df_stock
    else:
        df_all = pd.merge(df_all, df_stock, on="date", how="outer")

# 按日期排序
df_all.sort_values(by="date", inplace=True)
# 重置索引
df_all.reset_index(drop=True, inplace=True)

# -------------------------- 新增年份列（核心修改） --------------------------
# 1. 从日期列提取年份，转为整数格式（如2025）
df_all["year"] = pd.to_datetime(df_all["date"]).dt.year
# 2. 调整列的顺序：把"年份"列放到第二列（日期之后）
# 先获取所有列名
cols = df_all.columns.tolist()
# 移除"年份"列，再插入到索引1的位置（第二列）
cols.remove("year")
cols.insert(1, "year")
# 重新排序列
df_all = df_all[cols]

# -------------------------- 数据导出 --------------------------
output_full_path = f"{output_path}/{output_filename}"
df_all.to_excel(output_full_path, index=False)
print(f"数据已导出至：{output_full_path}")

# 登出baostock
bs.logout()