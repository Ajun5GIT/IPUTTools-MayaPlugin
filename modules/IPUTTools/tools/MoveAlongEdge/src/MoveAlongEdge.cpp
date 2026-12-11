#include <maya/MArgDatabase.h>
#include <maya/MColor.h>
#include <maya/MDagPath.h>
#include <maya/MEvent.h>
#include <maya/MFnPlugin.h>
#include <maya/MFnMesh.h>
#include <maya/MFnTransform.h>
#include <maya/MFrameContext.h>
#include <maya/MGlobal.h>
#include <maya/MItMeshEdge.h>
#include <maya/MItSelectionList.h>
#include <maya/MObject.h>
#include <maya/MPxCommand.h>
#include <maya/MPxContext.h>
#include <maya/MPxContextCommand.h>
#include <maya/MPxSelectionContext.h>
#include <maya/MPoint.h>
#include <maya/MPointArray.h>
#include <maya/MSelectionList.h>
#include <maya/MStatus.h>
#include <maya/MSyntax.h>
#include <maya/MString.h>
#include <maya/MStringArray.h>
#include <maya/MUIDrawManager.h>
#include <maya/MVector.h>

#include <algorithm>
#include <cmath>
#include <memory>
#include <vector>

namespace
{
constexpr double kEpsilon = 1.0e-8;
constexpr double kMinimumGuideSize = 0.1;
constexpr double kMaximumGuideSize = 1000.0;

/**
 * 小さすぎる数値を 0 として Maya へ返す文字列を作成する。
 *
 * @param value 文字列化する数値。
 * @return Maya のコマンド戻り値に使う数値文字列。
 */
MString sanitizedNumber(double value)
{
    if (std::abs(value) < 0.0000005)
    {
        value = 0.0;
    }
    MString text;
    text.set(value, 6);
    return text;
}

/**
 * ガイド表示設定を保持する。
 */
class GuideSettings
{
public:
    /**
     * ガイドサイズを設定する。
     *
     * @param size UI から渡されたガイドサイズ。
     */
    void setSize(double size)
    {
        guideSize = std::max(kMinimumGuideSize, std::min(kMaximumGuideSize, size));
    }

    /**
     * ガイドサイズを返す。
     *
     * @return 正規化済みのガイドサイズ。
     */
    double size() const
    {
        return guideSize;
    }

private:
    double guideSize = 1.0;
};

/**
 * 参照エッジの状態を保持する。
 */
class ReferenceState
{
public:
    /**
     * 参照エッジを設定する。
     *
     * @param edgeString Maya コンポーネント文字列。
     * @param direction 参照エッジの単位方向ベクトル。
     * @param center 参照エッジの中心座標。
     */
    void set(const MString& edgeString, const MVector& direction, const MPoint& center)
    {
        referenceEdgeString = edgeString;
        referenceDirection = direction;
        referenceCenter = center;
        hasReference = true;
    }

    /**
     * 参照エッジを解除する。
     */
    void clear()
    {
        referenceEdgeString.clear();
        referenceDirection = MVector(0.0, 0.0, 0.0);
        referenceCenter = MPoint(0.0, 0.0, 0.0);
        hasReference = false;
    }

    /**
     * 参照エッジ方向を反転する。
     *
     * @return 参照エッジが存在する場合は MS::kSuccess。
     */
    MStatus reverse()
    {
        if (!hasReference)
        {
            MGlobal::displayWarning("Move Along Edge: Reference edge is not loaded.");
            return MS::kFailure;
        }
        referenceDirection *= -1.0;
        return MS::kSuccess;
    }

    /**
     * 参照エッジが存在するかを返す。
     *
     * @return 参照エッジが存在する場合は true。
     */
    bool valid() const
    {
        return hasReference;
    }

    /**
     * 参照エッジ方向を返す。
     *
     * @return 参照エッジの単位方向ベクトル。
     */
    const MVector& direction() const
    {
        return referenceDirection;
    }

    /**
     * 参照エッジ中心を返す。
     *
     * @return 参照エッジ中心座標。
     */
    const MPoint& center() const
    {
        return referenceCenter;
    }

    /**
     * 参照エッジ文字列を返す。
     *
     * @return Maya コンポーネント文字列。
     */
    const MString& edgeString() const
    {
        return referenceEdgeString;
    }

    /**
     * Python UI が解析する状態文字列を作成する。
     *
     * @return key=value 形式の状態文字列。
     */
    MString queryString() const
    {
        MString result;
        result += "valid=";
        result += hasReference ? "1" : "0";
        result += ";edge=";
        result += referenceEdgeString;
        result += ";x=";
        result += sanitizedNumber(referenceDirection.x);
        result += ";y=";
        result += sanitizedNumber(referenceDirection.y);
        result += ";z=";
        result += sanitizedNumber(referenceDirection.z);
        result += ";cx=";
        result += sanitizedNumber(referenceCenter.x);
        result += ";cy=";
        result += sanitizedNumber(referenceCenter.y);
        result += ";cz=";
        result += sanitizedNumber(referenceCenter.z);
        return result;
    }

private:
    MVector referenceDirection = MVector(0.0, 0.0, 0.0);
    MPoint referenceCenter = MPoint(0.0, 0.0, 0.0);
    MString referenceEdgeString;
    bool hasReference = false;
};

ReferenceState gReferenceState;
GuideSettings gGuideSettings;

/**
 * 現在選択されている最初の mesh edge を参照情報へ変換する。
 */
class EdgeSelectionReader
{
public:
    /**
     * 選択中の最初のエッジ情報を読み取る。
     *
     * @param edgeString 読み取った Maya コンポーネント文字列。
     * @param direction 読み取った単位方向ベクトル。
     * @param center 読み取った中心座標。
     * @return 読み取りに成功した場合は MS::kSuccess。
     */
    MStatus readFirstEdge(MString& edgeString, MVector& direction, MPoint& center) const
    {
        MSelectionList selection;
        MStatus status = MGlobal::getActiveSelectionList(selection);
        if (!status || selection.length() == 0)
        {
            MGlobal::displayWarning("Move Along Edge: Select one mesh edge first.");
            return MS::kFailure;
        }

        MItSelectionList iterator(selection, MFn::kMeshEdgeComponent, &status);
        if (!status)
        {
            MGlobal::displayWarning("Move Along Edge: Failed to inspect the current selection.");
            return MS::kFailure;
        }

        for (; !iterator.isDone(); iterator.next())
        {
            status = readIteratorEdge(iterator, edgeString, direction, center);
            if (status == MS::kSuccess)
            {
                return status;
            }
        }

        MGlobal::displayWarning("Move Along Edge: No mesh edge component is selected.");
        return MS::kFailure;
    }

private:
    /**
     * selection iterator の現在要素からエッジ情報を読み取る。
     */
    MStatus readIteratorEdge(MItSelectionList& iterator, MString& edgeString, MVector& direction, MPoint& center) const
    {
        MStatus status;
        MDagPath dagPath;
        MObject component;
        status = iterator.getDagPath(dagPath, component);
        if (!status || component.isNull())
        {
            return MS::kFailure;
        }

        MItMeshEdge edgeIterator(dagPath, component, &status);
        if (!status || edgeIterator.isDone())
        {
            return MS::kFailure;
        }

        MPoint start = edgeIterator.point(0, MSpace::kWorld, &status);
        if (!status)
        {
            return MS::kFailure;
        }
        MPoint end = edgeIterator.point(1, MSpace::kWorld, &status);
        if (!status)
        {
            return MS::kFailure;
        }

        MVector vector = end - start;
        if (vector.length() < kEpsilon)
        {
            MGlobal::displayWarning("Move Along Edge: Selected edge length is too small.");
            return MS::kFailure;
        }

        vector.normalize();
        direction = vector;
        center = MPoint((start.x + end.x) * 0.5, (start.y + end.y) * 0.5, (start.z + end.z) * 0.5);
        edgeString = buildEdgeString(dagPath, edgeIterator);
        return MS::kSuccess;
    }

    /**
     * 方向を計算した実際の辺から名前を作成し、混在選択の先頭要素と取り違えない。
     *
     * @param dagPath 方向を取得したメッシュのパス。
     * @param edgeIterator 現在の参照辺を指すイテレータ。
     * @return 単一の辺を表す、長いDAGパス付きのコンポーネント名。
     */
    MString buildEdgeString(const MDagPath& dagPath, MItMeshEdge& edgeIterator) const
    {
        MDagPath componentPath(dagPath);
        if (componentPath.hasFn(MFn::kMesh))
        {
            componentPath.pop();
        }
        MString edgeString = componentPath.fullPathName();
        edgeString += ".e[";
        edgeString += edgeIterator.index();
        edgeString += "]";
        return edgeString;
    }
};

/**
 * 選択中のコンポーネントを参照方向へ移動する。
 *
 * @param direction 参照方向。
 * @param amount 移動量。
 * @param targets 操作開始時に固定した対象。
 * @return Maya move コマンドの実行結果。
 */
MStatus executeRelativeMove(const MVector& direction, double amount, const MSelectionList& targets)
{
    MStringArray names;
    MStatus status = targets.getSelectionStrings(names);
    if (!status || names.length() == 0)
    {
        return MS::kFailure;
    }

    MString command = "move -r -ws ";
    command += direction.x * amount;
    command += " ";
    command += direction.y * amount;
    command += " ";
    command += direction.z * amount;
    for (unsigned int index = 0; index < names.length(); ++index)
    {
        command += " \"";
        command += names[index];
        command += "\"";
    }
    command += ";";
    return MGlobal::executeCommand(command, false, false);
}

/** 一つの対象の実座標を保持し、差分移動による丸め誤差をUndoへ持ち越さない。 */
struct TargetPosition
{
    MDagPath path;
    MPointArray points;
    MVector translation;
    bool transform = false;
};

/** 固定した対象の座標を一括取得し、ソフト選択で動く頂点も保存する。 */
MStatus capturePositions(const MSelectionList& targets, std::vector<TargetPosition>& positions)
{
    positions.clear();
    MItSelectionList iterator(targets);
    for (; !iterator.isDone(); iterator.next())
    {
        TargetPosition item;
        MObject component;
        MStatus status = iterator.getDagPath(item.path, component);
        if (!status) return status;
        item.transform = component.isNull() && item.path.hasFn(MFn::kTransform);
        if (item.transform)
        {
            item.translation = MFnTransform(item.path).translation(MSpace::kTransform, &status);
        }
        else
        {
            if (item.path.hasFn(MFn::kTransform)) item.path.extendToShape();
            MFnMesh mesh(item.path, &status);
            if (!status) return status;
            status = mesh.getPoints(item.points, MSpace::kObject);
        }
        if (!status) return status;
        positions.push_back(item);
    }
    return MS::kSuccess;
}

/** 保存した実座標へ戻し、現在選択や参照エッジの状態には依存しない。 */
MStatus restorePositions(const std::vector<TargetPosition>& positions)
{
    for (const auto& item : positions)
    {
        MStatus status;
        if (item.transform)
        {
            MFnTransform transform(item.path, &status);
            if (!status) return status;
            status = transform.setTranslation(item.translation, MSpace::kTransform);
        }
        else
        {
            MFnMesh mesh(item.path, &status);
            if (!status) return status;
            MPointArray points(item.points);
            status = mesh.setPoints(points, MSpace::kObject);
            if (status) status = mesh.updateSurface();
        }
        if (!status) return status;
    }
    return MS::kSuccess;
}

/** 開始時の対象と方向を固定し、一つのUndoが開始値と最新値だけを保持する。 */
struct MovementEdit
{
    MSelectionList targets;
    MVector direction;
    double amount = 0.0;
    double startingAmount = 0.0;
    bool applied = false;
    bool accepting = false;
    bool afterReady = false;
    std::vector<TargetPosition> before;
    std::vector<TargetPosition> after;
};

std::weak_ptr<MovementEdit> gMovementDrag;
double gDisplayedAmount = 0.0;
}

/**
 * 選択中のエッジを参照エッジとして読み込むコマンド。
 */
class MoveAlongEdgeLoadReferenceCmd final : public MPxCommand
{
public:
    static void* creator()
    {
        return new MoveAlongEdgeLoadReferenceCmd();
    }

    MStatus doIt(const MArgList&) override
    {
        MString edge;
        MVector direction;
        MPoint center;
        EdgeSelectionReader reader;
        MStatus status = reader.readFirstEdge(edge, direction, center);
        if (!status)
        {
            return status;
        }

        gReferenceState.set(edge, direction, center);
        setResult(gReferenceState.queryString());
        MGlobal::executeCommand("refresh -f", false, false);
        return MS::kSuccess;
    }
};

/**
 * 参照エッジ状態を問い合わせるコマンド。
 */
class MoveAlongEdgeQueryCmd final : public MPxCommand
{
public:
    static void* creator()
    {
        return new MoveAlongEdgeQueryCmd();
    }

    MStatus doIt(const MArgList&) override
    {
        setResult(gReferenceState.queryString());
        return MS::kSuccess;
    }
};

/**
 * 参照エッジ状態を初期化するコマンド。
 */
class MoveAlongEdgeClearReferenceCmd final : public MPxCommand
{
public:
    static void* creator()
    {
        return new MoveAlongEdgeClearReferenceCmd();
    }

    MStatus doIt(const MArgList&) override
    {
        gReferenceState.clear();
        setResult(gReferenceState.queryString());
        MGlobal::executeCommand("refresh -f", false, false);
        return MS::kSuccess;
    }
};

/**
 * 参照エッジを選択し直すコマンド。
 */
class MoveAlongEdgeReselectReferenceCmd final : public MPxCommand
{
public:
    static void* creator()
    {
        return new MoveAlongEdgeReselectReferenceCmd();
    }

    MStatus doIt(const MArgList&) override
    {
        if (!gReferenceState.valid() || gReferenceState.edgeString().length() == 0)
        {
            MGlobal::displayWarning("Move Along Edge: Reference edge is not loaded.");
            return MS::kFailure;
        }

        MString command = "select -r \"";
        command += gReferenceState.edgeString();
        command += "\";";
        return MGlobal::executeCommand(command, false, false);
    }
};

/**
 * 参照エッジ方向を反転するコマンド。
 */
class MoveAlongEdgeReverseDirectionCmd final : public MPxCommand
{
public:
    static void* creator()
    {
        return new MoveAlongEdgeReverseDirectionCmd();
    }

    MStatus doIt(const MArgList&) override
    {
        MStatus status = gReferenceState.reverse();
        if (!status)
        {
            return status;
        }
        setResult(gReferenceState.queryString());
        MGlobal::executeCommand("refresh -f", false, false);
        return MS::kSuccess;
    }
};

/**
 * 選択コンポーネントを参照エッジ方向へ移動する undoable コマンド。
 */
class MoveAlongEdgeMoveCmd final : public MPxCommand
{
public:
    static void* creator()
    {
        return new MoveAlongEdgeMoveCmd();
    }

    static MSyntax syntaxCreator()
    {
        MSyntax syntax;
        syntax.addFlag("-d", "-delta", MSyntax::kDouble);
        syntax.addFlag("-dr", "-drag", MSyntax::kBoolean);
        syntax.addFlag("-sa", "-startingAmount", MSyntax::kDouble);
        return syntax;
    }

    bool isUndoable() const override
    {
        return state && std::abs(state->amount) > kEpsilon;
    }

    MStatus doIt(const MArgList& args) override
    {
        MStatus status;
        MArgDatabase database(syntax(), args, &status);
        if (!status)
        {
            return status;
        }

        state = std::make_shared<MovementEdit>();
        if (database.isFlagSet("-delta"))
        {
            status = database.getFlagArgument("-delta", 0, state->amount);
            if (!status)
            {
                return status;
            }
        }

        if (!gReferenceState.valid())
        {
            MGlobal::displayWarning("Move Along Edge: Reference edge is not loaded.");
            return MS::kFailure;
        }

        if (database.isFlagSet("-startingAmount"))
        {
            status = database.getFlagArgument("-startingAmount", 0, state->startingAmount);
            if (!status) return status;
        }
        bool drag = false;
        if (database.isFlagSet("-drag"))
        {
            status = database.getFlagArgument("-drag", 0, drag);
            if (!status) return status;
        }
        state->direction = gReferenceState.direction();
        status = MGlobal::getActiveSelectionList(state->targets);
        if (!status || state->targets.length() == 0) return MS::kFailure;
        status = capturePositions(state->targets, state->before);
        if (!status) return status;
        status = redoIt();
        if (status && drag)
        {
            state->accepting = true;
            gMovementDrag = state;
        }
        return status;
    }

    MStatus redoIt() override
    {
        MStatus status = state->afterReady ? restorePositions(state->after) : executeRelativeMove(state->direction, state->amount, state->targets);
        if (status && !state->afterReady)
        {
            status = capturePositions(state->targets, state->after);
            state->afterReady = status;
        }
        if (status)
        {
            state->applied = true;
            gDisplayedAmount = state->startingAmount + state->amount;
        }
        return status;
    }

    MStatus undoIt() override
    {
        state->accepting = false;
        MStatus status;
        if (!state->afterReady)
        {
            status = capturePositions(state->targets, state->after);
            if (!status) return status;
            state->afterReady = true;
        }
        status = restorePositions(state->before);
        if (status)
        {
            state->applied = false;
            gDisplayedAmount = state->startingAmount;
        }
        return status;
    }

private:
    std::shared_ptr<MovementEdit> state;
};

/** 進行中の移動量を置き換え、途中状態をUndo Stackへ追加しない。 */
class MoveAlongEdgeDragCmd final : public MPxCommand
{
public:
    static void* creator() { return new MoveAlongEdgeDragCmd(); }

    static MSyntax syntaxCreator()
    {
        MSyntax syntax;
        syntax.addFlag("-a", "-amount", MSyntax::kDouble);
        syntax.addFlag("-f", "-finish", MSyntax::kBoolean);
        syntax.enableQuery(true);
        return syntax;
    }

    bool isUndoable() const override { return false; }

    MStatus doIt(const MArgList& args) override
    {
        MStatus status;
        MArgDatabase database(syntax(), args, &status);
        if (!status) return status;
        if (database.isQuery())
        {
            setResult(gDisplayedAmount);
            return MS::kSuccess;
        }
        auto state = gMovementDrag.lock();
        if (database.isFlagSet("-finish"))
        {
            if (state)
            {
                state->accepting = false;
                if (state->applied && !state->afterReady)
                {
                    status = capturePositions(state->targets, state->after);
                    if (!status) return status;
                    state->afterReady = true;
                }
            }
            gMovementDrag.reset();
            return MS::kSuccess;
        }
        if (!state || !state->applied || !state->accepting) return MS::kFailure;
        double amount = state->amount;
        status = database.getFlagArgument("-amount", 0, amount);
        if (!status) return status;
        if (std::abs(amount - state->amount) < kEpsilon) return MS::kSuccess;
        status = executeRelativeMove(state->direction, amount - state->amount, state->targets);
        if (status)
        {
            state->amount = amount;
            state->afterReady = false;
            gDisplayedAmount = state->startingAmount + amount;
        }
        return status;
    }
};

/**
 * ガイド矢印サイズを設定または問い合わせるコマンド。
 */
class MoveAlongEdgeGuideSizeCmd final : public MPxCommand
{
public:
    static void* creator()
    {
        return new MoveAlongEdgeGuideSizeCmd();
    }

    static MSyntax syntaxCreator()
    {
        MSyntax syntax;
        syntax.addFlag("-s", "-size", MSyntax::kDouble);
        syntax.enableQuery(true);
        return syntax;
    }

    MStatus doIt(const MArgList& args) override
    {
        MStatus status;
        MArgDatabase database(syntax(), args, &status);
        if (!status)
        {
            return status;
        }

        if (database.isQuery())
        {
            setResult(gGuideSettings.size());
            return MS::kSuccess;
        }

        if (database.isFlagSet("-size"))
        {
            double size = 1.0;
            status = database.getFlagArgument("-size", 0, size);
            if (!status)
            {
                return status;
            }
            gGuideSettings.setSize(size);
        }

        setResult(gGuideSettings.size());
        MGlobal::executeCommand("refresh -f", false, false);
        return MS::kSuccess;
    }
};

/**
 * 参照エッジ方向をビューポートに描画する selection context。
 */
class MoveAlongEdgeGuideContext final : public MPxSelectionContext
{
public:
    MoveAlongEdgeGuideContext()
    {
        setTitleString("Move Along Edge Guide");
    }

    void toolOnSetup(MEvent&) override
    {
        setHelpString("Move Along Edge guide is visible. Select another tool to hide it.");
        setAllowPreSelectHilight();
        setAllowSoftSelect();
        setAllowSymmetry();
        setAllowDoubleClickAction();
    }

    MStatus drawFeedback(MHWRender::MUIDrawManager& drawManager, const MHWRender::MFrameContext&) override
    {
        drawGuide(drawManager);
        return MS::kSuccess;
    }

    MStatus doPress(MEvent& event, MHWRender::MUIDrawManager& drawManager, const MHWRender::MFrameContext& context) override
    {
        if (event.mouseButton() != MEvent::kLeftMouse)
        {
            return MPxSelectionContext::doPress(event, drawManager, context);
        }

        event.getPosition(marqueeStartX, marqueeStartY);
        marqueeEndX = marqueeStartX;
        marqueeEndY = marqueeStartY;
        marqueeAdjustment = selectionAdjustment(event);
        isDraggingMarquee = true;
        return MS::kSuccess;
    }

    MStatus doDrag(MEvent& event, MHWRender::MUIDrawManager& drawManager, const MHWRender::MFrameContext& context) override
    {
        if (!isDraggingMarquee)
        {
            return MPxSelectionContext::doDrag(event, drawManager, context);
        }

        event.getPosition(marqueeEndX, marqueeEndY);
        drawMarquee(drawManager);
        drawGuide(drawManager);
        return MS::kSuccess;
    }

    MStatus doRelease(MEvent& event, MHWRender::MUIDrawManager& drawManager, const MHWRender::MFrameContext& context) override
    {
        if (!isDraggingMarquee)
        {
            return MPxSelectionContext::doRelease(event, drawManager, context);
        }

        event.getPosition(marqueeEndX, marqueeEndY);
        isDraggingMarquee = false;

        const short dragWidth = static_cast<short>(std::abs(marqueeEndX - marqueeStartX));
        const short dragHeight = static_cast<short>(std::abs(marqueeEndY - marqueeStartY));
        if (dragWidth <= 2 && dragHeight <= 2)
        {
            return MGlobal::selectFromScreen(marqueeEndX, marqueeEndY, marqueeAdjustment, MGlobal::selectionMethod());
        }
        return MGlobal::selectFromScreen(marqueeStartX, marqueeStartY, marqueeEndX, marqueeEndY, marqueeAdjustment, MGlobal::selectionMethod());
    }

private:
    MGlobal::ListAdjustment selectionAdjustment(const MEvent& event) const
    {
        if (event.isModifierControl() && event.isModifierShift())
        {
            return MGlobal::kAddToList;
        }
        if (event.isModifierControl())
        {
            return MGlobal::kRemoveFromList;
        }
        if (event.isModifierShift())
        {
            return MGlobal::kXORWithList;
        }
        return MGlobal::kReplaceList;
    }

    void drawMarquee(MHWRender::MUIDrawManager& drawManager) const
    {
        const MPoint topLeft(static_cast<double>(marqueeStartX), static_cast<double>(marqueeStartY), 0.0);
        const MPoint topRight(static_cast<double>(marqueeEndX), static_cast<double>(marqueeStartY), 0.0);
        const MPoint bottomRight(static_cast<double>(marqueeEndX), static_cast<double>(marqueeEndY), 0.0);
        const MPoint bottomLeft(static_cast<double>(marqueeStartX), static_cast<double>(marqueeEndY), 0.0);

        drawManager.beginDrawable();
        drawManager.setColor(MColor(1.0f, 1.0f, 1.0f, 0.9f));
        drawManager.setLineWidth(1.0f);
        drawManager.line2d(topLeft, topRight);
        drawManager.line2d(topRight, bottomRight);
        drawManager.line2d(bottomRight, bottomLeft);
        drawManager.line2d(bottomLeft, topLeft);
        drawManager.endDrawable();
    }

    void drawGuide(MHWRender::MUIDrawManager& drawManager) const
    {
        if (!gReferenceState.valid() || gReferenceState.direction().length() < kEpsilon)
        {
            return;
        }

        MVector direction = gReferenceState.direction();
        direction.normalize();

        const double size = gGuideSettings.size();
        const double guideLength = 2.5 * size;
        const double coneHeight = 0.28 * size;
        const double coneRadius = 0.11 * size;
        const double sphereRadius = 0.09 * size;
        const double dotSpacing = 0.35 * size;
        const int dotCount = 10;

        const MPoint center = gReferenceState.center();
        const MPoint arrowEnd = center + direction * guideLength;
        const MPoint coneBase = arrowEnd - direction * coneHeight;

        MPointArray dots;
        for (int i = 1; i <= dotCount; ++i)
        {
            const double distance = dotSpacing * static_cast<double>(i);
            dots.append(center - direction * distance);
            dots.append(arrowEnd + direction * distance);
        }

        drawManager.beginDrawable();
        drawManager.setDepthPriority(10);
        drawManager.setColor(MColor(0.65f, 0.65f, 0.65f, 0.85f));
        drawManager.setPointSize(static_cast<float>(5.0 * size));
        drawManager.points(dots, false);
        drawManager.setColor(MColor(0.15f, 0.75f, 1.0f, 1.0f));
        drawManager.setLineWidth(static_cast<float>(3.0 * size));
        drawManager.line(center, coneBase);
        drawManager.setColor(MColor(0.95f, 0.95f, 0.95f, 1.0f));
        drawManager.sphere(center, sphereRadius, 12, 6, false);
        drawManager.setColor(MColor(0.15f, 0.75f, 1.0f, 1.0f));
        drawManager.cone(coneBase, direction, coneRadius, coneHeight, 16, true);
        drawManager.endDrawable();
    }

    bool isDraggingMarquee = false;
    short marqueeStartX = 0;
    short marqueeStartY = 0;
    short marqueeEndX = 0;
    short marqueeEndY = 0;
    MGlobal::ListAdjustment marqueeAdjustment = MGlobal::kReplaceList;
};

/**
 * MoveAlongEdgeGuideContext を作成する context command。
 */
class MoveAlongEdgeGuideContextCmd final : public MPxContextCommand
{
public:
    static void* creator()
    {
        return new MoveAlongEdgeGuideContextCmd();
    }

    MPxContext* makeObj() override
    {
        return new MoveAlongEdgeGuideContext();
    }
};

/**
 * Maya に MoveAlongEdge プラグインを登録する。
 */
MStatus initializePlugin(MObject obj)
{
    MStatus status;
    MFnPlugin plugin(obj, "AJ Tools", "1.4.0", "Any", &status);
    if (!status)
    {
        return status;
    }

    status = plugin.registerCommand("moveAlongEdgeLoadReference", MoveAlongEdgeLoadReferenceCmd::creator);
    if (!status) return status;
    status = plugin.registerCommand("moveAlongEdgeMove", MoveAlongEdgeMoveCmd::creator, MoveAlongEdgeMoveCmd::syntaxCreator);
    if (!status) return status;
    status = plugin.registerCommand("moveAlongEdgeDrag", MoveAlongEdgeDragCmd::creator, MoveAlongEdgeDragCmd::syntaxCreator);
    if (!status) return status;
    status = plugin.registerCommand("moveAlongEdgeReverseDirection", MoveAlongEdgeReverseDirectionCmd::creator);
    if (!status) return status;
    status = plugin.registerCommand("moveAlongEdgeReselectReference", MoveAlongEdgeReselectReferenceCmd::creator);
    if (!status) return status;
    status = plugin.registerCommand("moveAlongEdgeQuery", MoveAlongEdgeQueryCmd::creator);
    if (!status) return status;
    status = plugin.registerCommand("moveAlongEdgeClearReference", MoveAlongEdgeClearReferenceCmd::creator);
    if (!status) return status;
    status = plugin.registerCommand("moveAlongEdgeGuideSize", MoveAlongEdgeGuideSizeCmd::creator, MoveAlongEdgeGuideSizeCmd::syntaxCreator);
    if (!status) return status;
    status = plugin.registerContextCommand("moveAlongEdgeGuideContext", MoveAlongEdgeGuideContextCmd::creator);
    if (!status) return status;

    return MS::kSuccess;
}

/**
 * Maya から MoveAlongEdge プラグイン登録を解除する。
 */
MStatus uninitializePlugin(MObject obj)
{
    MFnPlugin plugin(obj);
    plugin.deregisterContextCommand("moveAlongEdgeGuideContext");
    plugin.deregisterCommand("moveAlongEdgeGuideSize");
    plugin.deregisterCommand("moveAlongEdgeClearReference");
    plugin.deregisterCommand("moveAlongEdgeQuery");
    plugin.deregisterCommand("moveAlongEdgeReselectReference");
    plugin.deregisterCommand("moveAlongEdgeReverseDirection");
    plugin.deregisterCommand("moveAlongEdgeMove");
    plugin.deregisterCommand("moveAlongEdgeDrag");
    plugin.deregisterCommand("moveAlongEdgeLoadReference");
    return MS::kSuccess;
}
