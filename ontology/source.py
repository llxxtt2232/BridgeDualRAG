"""Bridge O&M domain ontology O_B — source of truth.

This module is the *authoritative* definition of the ontology used by
BridgeDualRAG. ``build_ontology.py`` reads it and emits two artefacts:

* ``O_B.ttl``  — OWL 2 DL in Turtle serialisation (supplementary material)
* ``O_B.json`` — the same content as a plain JSON tree, consumed at runtime

Structure (Section 3.2.2 / Appendix E of the paper)::

    O_B
    ├── StructuralComponent   (15 structural systems → 378 component categories)
    ├── Defect
    ├── InspectionMetric
    └── AuxiliaryEntity

The 378 component categories are the *level-5* categories of the seven-level
LocCode. Sub-element vocabulary (level 7) is defined separately in
``SUBELEMENTS`` because it is a position vocabulary rather than a component
taxonomy.

Run ``python -m ontology.build_ontology --check`` to assert the counts.
"""

from __future__ import annotations

# --------------------------------------------------------------------------
# Top-level classes (Section 3.3.2(1))
# --------------------------------------------------------------------------

TOP_LEVEL_CLASSES = [
    (
        "StructuralComponent",
        "结构构件",
        "A physical member of the bridge that carries or transfers load and "
        "has a stable position-and-function identity across inspection batches.",
    ),
    (
        "Defect",
        "病害",
        "A time-dependent observation of deterioration attached to a host "
        "structural component; never merged across inspection batches.",
    ),
    (
        "InspectionMetric",
        "检测指标",
        "A quantitative measurement or graded evaluation attached to a host "
        "component and to a specific inspection batch.",
    ),
    (
        "AuxiliaryEntity",
        "辅助实体",
        "An entity with no physical identity (inspection method, maintenance "
        "measure, specification clause, replacement record); not spatially "
        "anchored.",
    ),
]

# --------------------------------------------------------------------------
# 15 structural systems (level 2 of the LocCode)
# --------------------------------------------------------------------------
# Each entry: (code, zh, en, parent_group)

STRUCTURAL_SYSTEMS = [
    ("SG", "主梁系统", "main_girder_system", "superstructure"),
    ("DS", "桥面板系统", "deck_slab_system", "superstructure"),
    ("DP", "横隔板系统", "diaphragm_system", "superstructure"),
    ("AR", "拱肋系统", "arch_rib_system", "superstructure"),
    ("SC", "斜拉索系统", "stay_cable_system", "superstructure"),
    ("MC", "主缆系统", "main_cable_system", "superstructure"),
    ("SU", "吊杆系统", "suspender_system", "superstructure"),
    ("ST", "加劲梁系统", "stiffening_girder_system", "superstructure"),
    ("PA", "墩台系统", "pier_abutment_system", "substructure"),
    ("FD", "基础系统", "foundation_system", "substructure"),
    ("BR", "支座系统", "bearing_system", "bearing"),
    ("PV", "桥面铺装系统", "deck_pavement_system", "deck"),
    ("EJ", "伸缩缝系统", "expansion_joint_system", "deck"),
    ("RL", "栏杆护栏系统", "railing_system", "auxiliary"),
    ("DR", "排水系统", "drainage_system", "auxiliary"),
]

SYSTEM_GROUPS = [
    ("superstructure", "上部结构"),
    ("substructure", "下部结构"),
    ("bearing", "支座系统"),
    ("deck", "桥面系"),
    ("auxiliary", "附属设施"),
]

# --------------------------------------------------------------------------
# 378 component categories (level 5 of the LocCode)
# --------------------------------------------------------------------------
# Each entry is "中文名|english_name". The English name is used to build the
# stable category identifier ``<system>:<english_name>``.

COMPONENT_CATEGORIES = {
    # ---- SG 主梁系统 (34) -------------------------------------------------
    "SG": [
        "钢箱梁-单箱单室|steel_box_girder_single_cell",
        "钢箱梁-单箱双室|steel_box_girder_twin_cell",
        "钢箱梁-单箱多室|steel_box_girder_multi_cell",
        "钢箱梁-双箱单室|steel_box_girder_twin_box",
        "钢箱梁-多箱多室|steel_box_girder_multi_box",
        "钢箱梁-扁平流线型|steel_box_girder_streamlined",
        "钢箱梁-倒梯形|steel_box_girder_inverted_trapezoid",
        "钢箱梁-带风嘴|steel_box_girder_with_fairing",
        "钢桁梁-华伦式|steel_truss_girder_warren",
        "钢桁梁-普拉特式|steel_truss_girder_pratt",
        "钢桁梁-豪式|steel_truss_girder_howe",
        "钢桁梁-再分式|steel_truss_girder_subdivided",
        "混凝土箱梁-单箱单室|concrete_box_girder_single_cell",
        "混凝土箱梁-单箱多室|concrete_box_girder_multi_cell",
        "混凝土箱梁-多箱多室|concrete_box_girder_multi_box",
        "混凝土箱梁-变高度|concrete_box_girder_variable_depth",
        "混凝土箱梁-节段拼装|concrete_box_girder_segmental",
        "混凝土箱梁-整体浇筑|concrete_box_girder_cast_in_place",
        "混凝土T梁-等截面|concrete_t_girder_constant_section",
        "混凝土T梁-变截面|concrete_t_girder_variable_section",
        "混凝土T梁-带马蹄|concrete_t_girder_with_haunch",
        "混凝土T梁-预制|concrete_t_girder_precast",
        "混凝土空心板-先张法|concrete_hollow_slab_pre_tensioned",
        "混凝土空心板-后张法|concrete_hollow_slab_post_tensioned",
        "混凝土实心板|concrete_solid_slab",
        "混凝土异形板|concrete_special_slab",
        "钢-混组合梁-钢箱组合|composite_girder_steel_box",
        "钢-混组合梁-钢桁组合|composite_girder_steel_truss",
        "钢-混组合梁-钢板梁组合|composite_girder_steel_plate",
        "钢-混组合梁-钢槽梁组合|composite_girder_steel_channel",
        "波形钢腹板箱梁|corrugated_web_box_girder",
        "钢槽梁|steel_channel_girder",
        "钢工字梁|steel_i_girder",
        "钢箱桁组合梁|steel_box_truss_composite_girder",
    ],
    # ---- DS 桥面板系统 (18) -----------------------------------------------
    "DS": [
        "预制混凝土桥面板-先张法|precast_deck_slab_pre_tensioned",
        "预制混凝土桥面板-后张法|precast_deck_slab_post_tensioned",
        "现浇混凝土桥面板|cast_in_place_deck_slab",
        "钢桥面板-正交异性|orthotropic_steel_deck",
        "钢桥面板-带U肋|steel_deck_with_u_rib",
        "钢桥面板-带板肋|steel_deck_with_plate_rib",
        "钢桥面板-带闭口肋|steel_deck_with_closed_rib",
        "组合桥面板-钢-混|composite_deck_steel_concrete",
        "组合桥面板-钢桁-混|composite_deck_truss_concrete",
        "桥面板-悬臂板|deck_slab_cantilever",
        "桥面板-内侧板|deck_slab_inner",
        "桥面板-湿接缝|deck_slab_wet_joint",
        "桥面板-纵向接缝|deck_slab_longitudinal_joint",
        "桥面板-横向接缝|deck_slab_transverse_joint",
        "桥面板-剪力键|deck_slab_shear_key",
        "桥面板-预应力束|deck_slab_tendon",
        "桥面板-临时支撑段|deck_slab_temporary_support_segment",
        "桥面板-合龙段|deck_slab_closure_segment",
    ],
    # ---- DP 横隔板系统 (14) -----------------------------------------------
    "DP": [
        "钢横隔板-实腹式|steel_diaphragm_solid_web",
        "钢横隔板-桁架式|steel_diaphragm_truss",
        "钢横隔板-框架式|steel_diaphragm_frame",
        "混凝土横隔板-实心|concrete_diaphragm_solid",
        "混凝土横隔板-空心|concrete_diaphragm_hollow",
        "横隔板-端横梁|diaphragm_end_cross_beam",
        "横隔板-中横梁|diaphragm_intermediate_cross_beam",
        "横隔板-支点横隔板|diaphragm_support",
        "横隔板-跨中横隔板|diaphragm_midspan",
        "横隔板-加劲肋|diaphragm_stiffener",
        "横隔板-连接板|diaphragm_splice_plate",
        "横隔板-拼接板|diaphragm_joint_plate",
        "横隔板-检修孔|diaphragm_inspection_opening",
        "横隔板-过人孔|diaphragm_manhole",
    ],
    # ---- AR 拱肋系统 (26) -------------------------------------------------
    "AR": [
        "混凝土拱肋-箱形|concrete_arch_rib_box",
        "混凝土拱肋-矩形|concrete_arch_rib_rectangular",
        "混凝土拱肋-工字形|concrete_arch_rib_i_section",
        "钢拱肋-箱形|steel_arch_rib_box",
        "钢拱肋-圆管|steel_arch_rib_circular_tube",
        "钢拱肋-哑铃形|steel_arch_rib_dumbbell",
        "钢拱肋-桁架式|steel_arch_rib_truss",
        "钢管混凝土拱肋-单管|cfst_arch_rib_single_tube",
        "钢管混凝土拱肋-哑铃形|cfst_arch_rib_dumbbell",
        "钢管混凝土拱肋-桁架|cfst_arch_rib_truss",
        "拱肋-上弦杆|arch_rib_top_chord",
        "拱肋-下弦杆|arch_rib_bottom_chord",
        "拱肋-腹杆|arch_rib_web_member",
        "拱肋-平联|arch_rib_lateral_bracing",
        "拱肋-横撑|arch_rib_cross_brace",
        "拱肋-K形撑|arch_rib_k_brace",
        "拱肋-米字撑|arch_rib_x_brace",
        "拱肋-拱脚|arch_rib_springing",
        "拱肋-拱顶|arch_rib_crown",
        "拱肋-变截面段|arch_rib_variable_section_segment",
        "拱肋-节段接头|arch_rib_segment_joint",
        "拱肋-法兰接头|arch_rib_flange_joint",
        "拱肋-焊接接头|arch_rib_welded_joint",
        "拱肋-栓接接头|arch_rib_bolted_joint",
        "拱肋-风撑|arch_rib_wind_brace",
        "拱肋-吊点|arch_rib_suspension_point",
    ],
    # ---- SC 斜拉索系统 (22) -----------------------------------------------
    "SC": [
        "斜拉索-平行钢丝|stay_cable_parallel_wire",
        "斜拉索-平行钢绞线|stay_cable_parallel_strand",
        "斜拉索-钢绞线群锚|stay_cable_multi_strand_anchor",
        "斜拉索-单根钢绞线|stay_cable_single_strand",
        "斜拉索-钢丝绳|stay_cable_wire_rope",
        "斜拉索-扇形布置|stay_cable_fan_arrangement",
        "斜拉索-竖琴形布置|stay_cable_harp_arrangement",
        "斜拉索-辐射形布置|stay_cable_radial_arrangement",
        "斜拉索-空间双索面|stay_cable_spatial_double_plane",
        "斜拉索-空间单索面|stay_cable_spatial_single_plane",
        "斜拉索-平面双索面|stay_cable_planar_double_plane",
        "斜拉索-中央索面|stay_cable_central_plane",
        "斜拉索-上锚头|stay_cable_upper_anchor_head",
        "斜拉索-下锚头|stay_cable_lower_anchor_head",
        "斜拉索-锚固段|stay_cable_anchorage_zone",
        "斜拉索-自由段|stay_cable_free_length",
        "斜拉索-索导管|stay_cable_guide_pipe",
        "斜拉索-减振器|stay_cable_damper",
        "斜拉索-阻尼器|stay_cable_viscous_damper",
        "斜拉索-索力传感器|stay_cable_force_sensor",
        "斜拉索-护套|stay_cable_sheath",
        "斜拉索-防水罩|stay_cable_waterproof_cover",
    ],
    # ---- MC 主缆系统 (20) -------------------------------------------------
    "MC": [
        "主缆-平行钢丝束|main_cable_parallel_wire_bundle",
        "主缆-预制平行钢丝索股|main_cable_ppw_strand",
        "主缆-空中纺丝法|main_cable_aerial_spinning",
        "主缆-单根钢丝|main_cable_single_wire",
        "主缆-索股|main_cable_strand",
        "主缆-锚跨索股|main_cable_anchor_span_strand",
        "主缆-散索鞍段|main_cable_splay_saddle_segment",
        "主缆-索夹|main_cable_clamp",
        "主缆-索夹-骑跨式|main_cable_clamp_saddle",
        "主缆-索夹-销接式|main_cable_clamp_pinned",
        "主缆-主索鞍|main_cable_tower_saddle",
        "主缆-散索鞍|main_cable_splay_saddle",
        "主缆-锚碇锚固系统|main_cable_anchorage_system",
        "主缆-锚杆|main_cable_anchor_rod",
        "主缆-锚固块|main_cable_anchor_block",
        "主缆-防护缠丝|main_cable_wrapping_wire",
        "主缆-除湿系统|main_cable_dehumidification",
        "主缆-检修步道|main_cable_inspection_walkway",
        "主缆-扶手绳|main_cable_hand_rope",
        "主缆-缠丝防护层|main_cable_wrapping_protection_layer",
    ],
    # ---- SU 吊杆系统 (18) -------------------------------------------------
    "SU": [
        "吊杆-平行钢丝|suspender_parallel_wire",
        "吊杆-钢绞线|suspender_strand",
        "吊杆-钢丝绳|suspender_wire_rope",
        "吊杆-刚性吊杆|suspender_rigid",
        "吊杆-柔性吊杆|suspender_flexible",
        "吊杆-上端锚头|suspender_upper_anchor_head",
        "吊杆-下端锚头|suspender_lower_anchor_head",
        "吊杆-叉耳连接|suspender_clevis_connection",
        "吊杆-销轴连接|suspender_pin_connection",
        "吊杆-索夹连接|suspender_clamp_connection",
        "吊杆-锚箱|suspender_anchor_box",
        "吊杆-减振器|suspender_damper",
        "吊杆-护套|suspender_sheath",
        "吊杆-张拉端|suspender_tensioning_end",
        "吊杆-固定端|suspender_fixed_end",
        "吊杆-调节装置|suspender_adjustment_device",
        "吊杆-防水构造|suspender_waterproofing",
        "吊杆-检修爬梯|suspender_inspection_ladder",
    ],
    # ---- ST 加劲梁系统 (24) -----------------------------------------------
    "ST": [
        "加劲梁-钢箱梁|stiffening_girder_steel_box",
        "加劲梁-钢桁梁|stiffening_girder_steel_truss",
        "加劲梁-混凝土箱梁|stiffening_girder_concrete_box",
        "加劲梁-钢-混组合|stiffening_girder_composite",
        "加劲梁-扁平流线型钢箱|stiffening_girder_streamlined_box",
        "加劲梁-倒梯形钢箱|stiffening_girder_inverted_trapezoid_box",
        "加劲梁-单箱单室|stiffening_girder_single_cell",
        "加劲梁-单箱多室|stiffening_girder_multi_cell",
        "加劲梁-多箱单室|stiffening_girder_multi_box",
        "加劲梁-上弦杆|stiffening_girder_top_chord",
        "加劲梁-下弦杆|stiffening_girder_bottom_chord",
        "加劲梁-腹杆|stiffening_girder_web_member",
        "加劲梁-平联|stiffening_girder_lateral_bracing",
        "加劲梁-横联|stiffening_girder_transverse_bracing",
        "加劲梁-节点板|stiffening_girder_gusset_plate",
        "加劲梁-弦杆接头|stiffening_girder_chord_joint",
        "加劲梁-腹杆接头|stiffening_girder_web_joint",
        "加劲梁-桥面系|stiffening_girder_deck_system",
        "加劲梁-风嘴|stiffening_girder_fairing",
        "加劲梁-导流板|stiffening_girder_deflector",
        "加劲梁-检修车轨道|stiffening_girder_inspection_rail",
        "加劲梁-吊点|stiffening_girder_suspension_point",
        "加劲梁-支承牛腿|stiffening_girder_support_corbet",
        "加劲梁-伸缩装置连接段|stiffening_girder_expansion_joint_segment",
    ],
    # ---- PA 墩台系统 (36) -------------------------------------------------
    "PA": [
        "桥墩-柱式墩|pier_column",
        "桥墩-双柱式墩|pier_twin_column",
        "桥墩-多柱式墩|pier_multi_column",
        "桥墩-矩形墩|pier_rectangular",
        "桥墩-圆端形墩|pier_round_ended",
        "桥墩-尖端形墩|pier_pointed",
        "桥墩-空心墩|pier_hollow",
        "桥墩-实心墩|pier_solid",
        "桥墩-薄壁墩|pier_thin_walled",
        "桥墩-独柱墩|pier_single_column",
        "桥墩-门式墩|pier_portal",
        "桥墩-框架墩|pier_frame",
        "桥墩-花瓶墩|pier_vase_shaped",
        "桥墩-双壁墩|pier_twin_wall",
        "桥墩-塔式墩|pier_tower",
        "桥墩-过渡墩|pier_transition",
        "桥墩-制动墩|pier_braking",
        "桥墩-防撞墩|pier_anti_collision",
        "桥墩-墩身|pier_shaft",
        "桥墩-墩帽|pier_cap",
        "桥墩-墩颈|pier_neck",
        "桥墩-托盘|pier_pedestal",
        "桥墩-系梁|pier_tie_beam",
        "桥墩-盖梁|pier_pile_cap_beam",
        "桥台-重力式桥台|abutment_gravity",
        "桥台-U形桥台|abutment_u_shaped",
        "桥台-耳墙式桥台|abutment_wing_wall",
        "桥台-桩柱式桥台|abutment_pile_column",
        "桥台-框架式桥台|abutment_frame",
        "桥台-锚定板桥台|abutment_anchor_slab",
        "桥台-台身|abutment_body",
        "桥台-台帽|abutment_cap",
        "桥台-耳墙|abutment_wing",
        "桥台-背墙|abutment_backwall",
        "桥台-锥坡|abutment_cone_slope",
        "桥台-搭板|abutment_approach_slab",
    ],
    # ---- FD 基础系统 (30) -------------------------------------------------
    "FD": [
        "基础-扩大基础|foundation_spread",
        "基础-桩基础|foundation_pile",
        "基础-群桩基础|foundation_pile_group",
        "基础-沉井基础|foundation_caisson",
        "基础-沉箱基础|foundation_box_caisson",
        "基础-管柱基础|foundation_tubular_column",
        "基础-地下连续墙|foundation_diaphragm_wall",
        "基础-承台|foundation_pile_cap",
        "基础-系梁|foundation_tie_beam",
        "基础-桩身|foundation_pile_shaft",
        "基础-桩帽|foundation_pile_head",
        "基础-钢护筒|foundation_steel_casing",
        "基础-钢筋笼|foundation_rebar_cage",
        "基础-锚碇基础|foundation_anchorage",
        "基础-重力式锚碇|foundation_gravity_anchorage",
        "基础-隧道式锚碇|foundation_tunnel_anchorage",
        "基础-地下连续墙锚碇|foundation_diaphragm_wall_anchorage",
        "基础-桩基锚碇|foundation_pile_anchorage",
        "基础-围堰|foundation_cofferdam",
        "基础-钢板桩围堰|foundation_sheet_pile_cofferdam",
        "基础-双壁钢围堰|foundation_double_wall_cofferdam",
        "基础-封底混凝土|foundation_seal_concrete",
        "基础-基坑支护|foundation_excavation_support",
        "基础-地基加固|foundation_ground_improvement",
        "基础-注浆加固|foundation_grouting",
        "基础-承台预埋件|foundation_pile_cap_embedment",
        "基础-接地装置|foundation_earthing",
        "基础-检测管|foundation_inspection_pipe",
        "基础-声测管|foundation_acoustic_pipe",
        "基础-降水井|foundation_dewatering_well",
    ],
    # ---- BR 支座系统 (32) -------------------------------------------------
    "BR": [
        "支座-盆式橡胶支座|bearing_pot_rubber",
        "支座-球型钢支座|bearing_spherical_steel",
        "支座-板式橡胶支座|bearing_laminated_rubber",
        "支座-辊轴支座|bearing_roller",
        "支座-摇轴支座|bearing_rocker",
        "支座-弧形支座|bearing_arc",
        "支座-球面支座|bearing_spherical",
        "支座-柱面支座|bearing_cylindrical",
        "支座-蝶形支座|bearing_butterfly",
        "支座-铅芯橡胶支座|bearing_lead_rubber",
        "支座-高阻尼橡胶支座|bearing_high_damping_rubber",
        "支座-摩擦摆支座|bearing_friction_pendulum",
        "支座-滑板支座|bearing_sliding_plate",
        "支座-固定支座|bearing_fixed",
        "支座-单向活动支座|bearing_unidirectional_movable",
        "支座-双向活动支座|bearing_bidirectional_movable",
        "支座-抗拔支座|bearing_uplift_resistant",
        "支座-抗风支座|bearing_wind_resistant",
        "支座-抗震支座|bearing_seismic",
        "支座-临时支座|bearing_temporary",
        "支座-支座垫石|bearing_pedestal",
        "支座-锚栓|bearing_anchor_bolt",
        "支座-限位块|bearing_restraint_block",
        "支座-挡块|bearing_stopper",
        "支座-防落梁装置|bearing_anti_fall_beam_device",
        "支座-支座板|bearing_plate",
        "支座-上摆|bearing_upper_shoe",
        "支座-下摆|bearing_lower_shoe",
        "支座-销轴|bearing_pin",
        "支座-聚四氟乙烯滑板|bearing_ptfe_slide",
        "支座-密封圈|bearing_seal_ring",
        "支座-支座安装螺栓|bearing_installation_bolt",
    ],
    # ---- PV 桥面铺装系统 (22) ---------------------------------------------
    "PV": [
        "铺装-沥青混凝土上面层|pavement_asphalt_surface_course",
        "铺装-沥青混凝土下面层|pavement_asphalt_binder_course",
        "铺装-改性沥青玛蹄脂碎石|pavement_sma",
        "铺装-环氧沥青混凝土|pavement_epoxy_asphalt",
        "铺装-浇注式沥青混凝土|pavement_gussasphalt",
        "铺装-水泥混凝土铺装|pavement_cement_concrete",
        "铺装-钢纤维混凝土铺装|pavement_steel_fibre_concrete",
        "铺装-防水粘结层|pavement_waterproof_bonding_layer",
        "铺装-防水卷材|pavement_waterproof_membrane",
        "铺装-防水涂料|pavement_waterproof_coating",
        "铺装-应力吸收层|pavement_stress_absorbing_layer",
        "铺装-粘层油|pavement_tack_coat",
        "铺装-透层油|pavement_prime_coat",
        "铺装-封层|pavement_seal_coat",
        "铺装-铣刨层|pavement_milling_layer",
        "铺装-调平层|pavement_levelling_course",
        "铺装-找平层|pavement_blinding_course",
        "铺装-桥面抛丸处理层|pavement_shot_blasted_surface",
        "铺装-防滑磨耗层|pavement_anti_skid_wearing_course",
        "铺装-彩色铺装|pavement_coloured",
        "铺装-中央分隔带铺装|pavement_median",
        "铺装-人行道铺装|pavement_sidewalk",
    ],
    # ---- EJ 伸缩缝系统 (24) -----------------------------------------------
    "EJ": [
        "伸缩缝-模数式|expansion_joint_modular",
        "伸缩缝-梳齿板式|expansion_joint_finger_plate",
        "伸缩缝-板式橡胶|expansion_joint_plate_rubber",
        "伸缩缝-钢制支承式|expansion_joint_steel_supported",
        "伸缩缝-对接式|expansion_joint_butt",
        "伸缩缝-填充式|expansion_joint_filled",
        "伸缩缝-无缝式|expansion_joint_seamless",
        "伸缩缝-单缝|expansion_joint_single_gap",
        "伸缩缝-双缝|expansion_joint_double_gap",
        "伸缩缝-多缝|expansion_joint_multi_gap",
        "伸缩缝-异形钢|expansion_joint_profiled_steel",
        "伸缩缝-边梁|expansion_joint_edge_beam",
        "伸缩缝-中梁|expansion_joint_centre_beam",
        "伸缩缝-横梁|expansion_joint_cross_beam",
        "伸缩缝-位移箱|expansion_joint_displacement_box",
        "伸缩缝-支承横梁|expansion_joint_support_cross_beam",
        "伸缩缝-滑动支承|expansion_joint_sliding_support",
        "伸缩缝-锚固钢筋|expansion_joint_anchor_rebar",
        "伸缩缝-过渡区混凝土|expansion_joint_transition_concrete",
        "伸缩缝-止水带|expansion_joint_waterstop",
        "伸缩缝-排水槽|expansion_joint_drainage_channel",
        "伸缩缝-防护罩|expansion_joint_cover",
        "伸缩缝-防撞护栏连接段|expansion_joint_barrier_connection",
        "伸缩缝-检修盖板|expansion_joint_inspection_cover",
    ],
    # ---- RL 栏杆护栏系统 (26) ---------------------------------------------
    "RL": [
        "护栏-混凝土防撞护栏|railing_concrete_barrier",
        "护栏-钢护栏|railing_steel",
        "护栏-组合式护栏|railing_composite",
        "护栏-缆索护栏|railing_cable",
        "护栏-梁柱式钢护栏|railing_beam_post_steel",
        "护栏-墙式护栏|railing_wall",
        "护栏-金属梁柱式|railing_metal_beam_post",
        "护栏-混凝土墙式|railing_concrete_wall",
        "护栏-新泽西式|railing_new_jersey",
        "护栏-F形|railing_f_shape",
        "护栏-单坡式|railing_single_slope",
        "护栏-加强型|railing_reinforced",
        "护栏-防撞垫|railing_crash_cushion",
        "护栏-缓冲设施|railing_buffer_facility",
        "护栏-端头|railing_terminal",
        "护栏-过渡段|railing_transition",
        "栏杆-人行栏杆|balustrade_pedestrian",
        "栏杆-不锈钢栏杆|balustrade_stainless_steel",
        "栏杆-铸铁栏杆|balustrade_cast_iron",
        "栏杆-混凝土栏杆|balustrade_concrete",
        "栏杆-钢制栏杆|balustrade_steel",
        "栏杆-扶手|balustrade_handrail",
        "栏杆-立柱|balustrade_post",
        "栏杆-横杆|balustrade_rail",
        "栏杆-栏板|balustrade_panel",
        "栏杆-底座|balustrade_base",
    ],
    # ---- DR 排水系统 (32) -------------------------------------------------
    "DR": [
        "排水-泄水管|drain_scupper_pipe",
        "排水-铸铁泄水管|drain_cast_iron_scupper",
        "排水-UPVC泄水管|drain_upvc_scupper",
        "排水-不锈钢泄水管|drain_stainless_scupper",
        "排水-竖向泄水管|drain_vertical_scupper",
        "排水-横向泄水管|drain_transverse_scupper",
        "排水-集水井|drain_sump",
        "排水-集水口|drain_inlet",
        "排水-排水沟|drain_gutter",
        "排水-边沟|drain_side_gutter",
        "排水-截水沟|drain_interceptor_ditch",
        "排水-急流槽|drain_chute",
        "排水-跌水|drain_drop",
        "排水-沉砂池|drain_sand_trap",
        "排水-检查井|drain_manhole",
        "排水-雨水口|drain_gully",
        "排水-雨水斗|drain_rain_hopper",
        "排水-落水管|drain_downpipe",
        "排水-干管|drain_main_pipe",
        "排水-支管|drain_branch_pipe",
        "排水-横向排水管|drain_transverse_pipe",
        "排水-纵向排水管|drain_longitudinal_pipe",
        "排水-泵站|drain_pump_station",
        "排水-潜水泵|drain_submersible_pump",
        "排水-止回阀|drain_check_valve",
        "排水-闸阀|drain_gate_valve",
        "排水-管道支架|drain_pipe_bracket",
        "排水-管道吊架|drain_pipe_hanger",
        "排水-伸缩节|drain_expansion_bellows",
        "排水-防水套管|drain_waterproof_sleeve",
        "排水-通气孔|drain_vent",
        "排水-清扫口|drain_cleanout",
    ],
}

# --------------------------------------------------------------------------
# Sub-element / sub-location vocabulary (level 7 of the LocCode)
# --------------------------------------------------------------------------
# This is a *position* vocabulary, not a component taxonomy, so it is kept
# separate from the 378 level-5 categories.

SUBELEMENTS = [
    ("top_plate", "顶板"),
    ("bottom_plate", "底板"),
    ("web", "腹板"),
    ("flange", "翼缘板"),
    ("stiffener", "加劲肋"),
    ("diaphragm", "横隔板"),
    ("joint", "接头"),
    ("end", "端部"),
    ("midspan", "跨中"),
    ("support", "支点"),
    ("anchorage", "锚固区"),
    ("surface", "表面"),
    ("inner_side", "内侧"),
    ("outer_side", "外侧"),
    ("upper_part", "上部"),
    ("lower_part", "下部"),
    ("root", "根部"),
    ("tip", "端部/尖端"),
]

# --------------------------------------------------------------------------
# Relations (Section 3.3.2(3))
# --------------------------------------------------------------------------

RELATIONS = {
    "structural": [
        ("part_of", "属于", "StructuralComponent → StructuralComponent"),
        ("adjacent_to", "相邻于", "StructuralComponent → StructuralComponent"),
        ("supported_by", "支承于", "StructuralComponent → StructuralComponent"),
        ("located_at", "位于", "StructuralComponent → StructuralComponent"),
    ],
    "state": [
        ("has_defect", "存在病害", "StructuralComponent → Defect"),
        ("has_metric", "具有指标", "StructuralComponent → InspectionMetric"),
        ("has_value", "取值", "InspectionMetric → AuxiliaryEntity"),
        ("has_evaluation", "评定为", "Defect/InspectionMetric → AuxiliaryEntity"),
    ],
    "temporal": [
        ("observed_at", "观测于", "Defect/InspectionMetric → AuxiliaryEntity(batch)"),
        ("evolved_from", "演化自", "Defect → Defect"),
    ],
    "specification_maintenance": [
        ("specified_by", "依据", "Defect/InspectionMetric → AuxiliaryEntity(clause)"),
        ("repaired_by", "维修方式", "StructuralComponent → AuxiliaryEntity(measure)"),
        ("recommend_measure", "建议措施", "Defect → AuxiliaryEntity(measure)"),
    ],
    "causal": [
        ("cause", "导致", "AuxiliaryEntity → Defect"),
        ("aggravate", "加剧", "AuxiliaryEntity → Defect"),
    ],
    "lifecycle": [
        # Replaced components: the BPT node is a position-and-function identity.
        ("replaced_at", "更换于", "StructuralComponent → AuxiliaryEntity(replacement)"),
    ],
    "cross_layer": [
        # Stored as cross-layer mappings, not as edges of G_MM (Eq. 15).
        ("extracted_from", "抽取自", "Entity → MSL node of T_sem"),
        ("anchored_to", "锚定到", "Entity → component node of T_phy"),
        ("evidenced_by", "证据为", "Entity/Relation → evidence node of E_evi"),
    ],
}

# --------------------------------------------------------------------------
# Defect / metric / auxiliary vocabularies (illustrative, not exhaustive)
# --------------------------------------------------------------------------

DEFECT_TYPES = [
    ("crack", "裂缝"),
    ("corrosion", "锈蚀"),
    ("spalling", "剥落"),
    ("honeycomb", "蜂窝麻面"),
    ("wire_breakage", "断丝"),
    ("cable_corrosion", "缆索锈蚀"),
    ("anchor_head_damage", "锚头损伤"),
    ("deformation", "变形"),
    ("settlement", "沉降"),
    ("displacement", "位移"),
    ("bearing_extrusion", "支座挤出"),
    ("bearing_slip", "支座滑移"),
    ("joint_leakage", "伸缩缝渗漏"),
    ("pavement_rutting", "铺装车辙"),
    ("pavement_cracking", "铺装开裂"),
    ("drain_blockage", "排水堵塞"),
    ("railing_damage", "护栏损伤"),
    ("scour", "冲刷"),
    ("rebar_exposure", "钢筋外露"),
    ("delamination", "分层"),
]

METRIC_TYPES = [
    ("crack_width", "裂缝宽度", "mm"),
    ("crack_length", "裂缝长度", "m"),
    ("crack_area", "裂缝面积", "m²"),
    ("deflection", "挠度", "mm"),
    ("strain", "应变", "με"),
    ("cable_force", "索力", "kN"),
    ("suspender_force", "吊杆力", "kN"),
    ("broken_wire_count", "断丝数", "根"),
    ("corrosion_area", "锈蚀面积", "m²"),
    ("corrosion_depth", "锈蚀深度", "mm"),
    ("settlement_value", "沉降值", "mm"),
    ("displacement_value", "位移值", "mm"),
    ("bearing_displacement", "支座位移", "mm"),
    ("expansion_joint_gap", "伸缩缝间隙", "mm"),
    ("pavement_rutting_depth", "车辙深度", "mm"),
    ("friction_coefficient", "摩擦系数", "-"),
    ("technical_condition_score", "技术状况评分", "-"),
    ("component_condition_grade", "部件状况等级", "1-5"),
]

AUXILIARY_TYPES = [
    ("inspection_method", "检测方法"),
    ("maintenance_measure", "养护措施"),
    ("specification_clause", "规范条文"),
    ("inspection_batch", "检测批次"),
    ("replacement_record", "更换记录"),
    ("evaluation_grade", "评定等级"),
    ("material", "材料"),
    ("construction_stage", "施工阶段"),
]

# --------------------------------------------------------------------------
# Carriageway side vocabulary (level 4 of the LocCode)
# --------------------------------------------------------------------------

CARRIAGEWAY_SIDES = [
    ("left", "左幅"),
    ("right", "右幅"),
    ("median", "中央分隔带"),
    ("upstream", "上游侧"),
    ("downstream", "下游侧"),
    ("inner", "内侧"),
    ("outer", "外侧"),
]

#: Tolerance (metres) on the lateral offset from the alignment centreline.
#: Elements within this band, or located in the median, are assigned a null
#: level-4 value and routed to the exception pool (Section 3.2.2(3)).
SIDE_NULL_TOLERANCE_M = 0.5

# --------------------------------------------------------------------------
# Expected counts — asserted by build_ontology.py --check
# --------------------------------------------------------------------------

EXPECTED_COUNTS = {
    "top_level_classes": 4,
    "structural_systems": 15,
    "component_categories": 378,
}

#: Per-system category counts, asserted individually so that an accidental
#: edit to one system cannot be masked by a compensating change elsewhere.
EXPECTED_PER_SYSTEM = {
    "SG": 34, "DS": 18, "DP": 14, "AR": 26, "SC": 22, "MC": 20, "SU": 18,
    "ST": 24, "PA": 36, "FD": 30, "BR": 32, "PV": 22, "EJ": 24, "RL": 26,
    "DR": 32,
}


def parse_category(raw: str) -> tuple[str, str]:
    """Split a ``"中文|english"`` entry into ``(zh, en)``."""
    zh, _, en = raw.partition("|")
    return zh.strip(), en.strip()


def category_id(system_code: str, en_name: str) -> str:
    """Stable identifier for a component category."""
    return f"{system_code}:{en_name}"


def all_categories() -> list[dict]:
    """Return every component category as a dict."""
    out = []
    for code, zh_sys, en_sys, group in STRUCTURAL_SYSTEMS:
        for raw in COMPONENT_CATEGORIES.get(code, []):
            zh, en = parse_category(raw)
            out.append(
                {
                    "id": category_id(code, en),
                    "zh": zh,
                    "en": en,
                    "system": code,
                    "system_zh": zh_sys,
                    "system_en": en_sys,
                    "group": group,
                }
            )
    return out
